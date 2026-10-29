package site.ycsb.db;

import java.io.IOException;
import java.io.UnsupportedEncodingException;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import java.util.Vector;

import org.apache.http.client.methods.CloseableHttpResponse;
import org.apache.http.client.methods.HttpDelete;
import org.apache.http.client.methods.HttpGet;
import org.apache.http.client.methods.HttpPut;
import org.apache.http.client.methods.HttpRequestBase;
import org.apache.http.entity.ContentType;
import org.apache.http.entity.StringEntity;
import org.apache.http.impl.client.CloseableHttpClient;
import org.apache.http.impl.client.HttpClients;
import org.apache.http.util.EntityUtils;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;

import site.ycsb.ByteIterator;
import site.ycsb.DB;
import site.ycsb.DBException;
import site.ycsb.Status;
import site.ycsb.StringByteIterator;

/**
 * YCSB client for Apache CouchDB, using its HTTP API.
 *
 * <p>All records are stored in the configured database, whatever the YCSB
 * table name: CouchDB has no collections inside a database. The record key is
 * used as the document {@code _id} and every field is stored as a string.</p>
 *
 * <p>The database is created on startup if it does not exist yet.</p>
 */
public class CouchDbClient extends DB {

  /** Base URL of the CouchDB server. */
  public static final String URL_PROPERTY = "couchdb.url";

  /** Name of the database holding the benchmark documents. */
  public static final String DATABASE_PROPERTY = "couchdb.database";

  /** User name for HTTP basic authentication (optional). */
  public static final String USERNAME_PROPERTY = "couchdb.username";

  /** Password for HTTP basic authentication (optional). */
  public static final String PASSWORD_PROPERTY = "couchdb.password";

  /**
   * Returned when CouchDB rejects a write because the document revision
   * changed in between (HTTP 409), e.g. two threads updating the same record.
   */
  public static final Status CONFLICT = new Status(
      "CONFLICT", "The document was modified concurrently.");

  private static final TypeReference<Map<String, Object>> JSON_OBJECT =
      new TypeReference<Map<String, Object>>() { };

  private CloseableHttpClient httpClient;
  private ObjectMapper objectMapper;
  private String databaseUrl;
  private String authorization;

  @Override
  public void init() throws DBException {
    Properties properties = getProperties();

    String serverUrl = properties.getProperty(
        URL_PROPERTY, "http://localhost:5984");

    String databaseName = properties.getProperty(
        DATABASE_PROPERTY, "ycsb");

    String username = properties.getProperty(USERNAME_PROPERTY);

    String password = properties.getProperty(PASSWORD_PROPERTY, "");

    if (serverUrl.endsWith("/")) {
      serverUrl = serverUrl.substring(0, serverUrl.length() - 1);
    }

    databaseUrl = serverUrl + "/" + databaseName;

    if (username != null) {
      authorization = "Basic " + Base64.getEncoder().encodeToString(
          (username + ":" + password).getBytes(StandardCharsets.UTF_8));
    }

    httpClient = HttpClients.createDefault();

    objectMapper = new ObjectMapper();

    createDatabaseIfMissing();
  }

  @Override
  public void cleanup() throws DBException {
    if (httpClient != null) {
      try {
        httpClient.close();
      } catch (IOException e) {
        throw new DBException(e);
      }
    }
  }

  @Override
  public Status read(
      String table,
      String key,
      Set<String> fields,
      Map<String, ByteIterator> result) {

    try {
      HttpGet request = authorize(new HttpGet(documentUrl(key)));

      try (CloseableHttpResponse response = httpClient.execute(request)) {

        int statusCode = response.getStatusLine().getStatusCode();

        String json = EntityUtils.toString(response.getEntity());

        if (statusCode == 404) {
          return Status.NOT_FOUND;
        }

        if (statusCode != 200) {
          return Status.ERROR;
        }

        copyFields(objectMapper.readValue(json, JSON_OBJECT), fields, result);

        return Status.OK;
      }

    } catch (Exception e) {
      e.printStackTrace();
      return Status.ERROR;
    }
  }

  @Override
  @SuppressWarnings("unchecked")
  public Status scan(
      String table,
      String startkey,
      int recordcount,
      Set<String> fields,
      Vector<HashMap<String, ByteIterator>> result) {

    try {
      // _all_docs is sorted by _id, so this returns the records that follow
      // startkey in key order.
      String url = databaseUrl
          + "/_all_docs"
          + "?include_docs=true"
          + "&startkey=" + URLEncoder.encode("\"" + startkey + "\"", "UTF-8")
          + "&limit=" + recordcount;

      HttpGet request = authorize(new HttpGet(url));

      try (CloseableHttpResponse response = httpClient.execute(request)) {

        int statusCode = response.getStatusLine().getStatusCode();

        String json = EntityUtils.toString(response.getEntity());

        if (statusCode != 200) {
          return Status.ERROR;
        }

        Object rows = objectMapper.readValue(json, JSON_OBJECT).get("rows");

        if (!(rows instanceof List)) {
          return Status.ERROR;
        }

        for (Map<String, Object> row : (List<Map<String, Object>>) rows) {

          Object document = row.get("doc");

          if (!(document instanceof Map)) {
            continue;
          }

          HashMap<String, ByteIterator> record = new HashMap<>();

          copyFields((Map<String, Object>) document, fields, record);

          result.add(record);
        }

        return Status.OK;
      }

    } catch (Exception e) {
      e.printStackTrace();
      return Status.ERROR;
    }
  }

  @Override
  public Status update(
      String table,
      String key,
      Map<String, ByteIterator> values) {

    try {
      String url = documentUrl(key);

      // CouchDB has no partial update: read the document to get its current
      // revision (_rev), then write the whole document back. This costs two
      // HTTP round trips where MongoDB needs one.
      HttpGet getRequest = authorize(new HttpGet(url));

      Map<String, Object> document;

      try (CloseableHttpResponse getResponse = httpClient.execute(getRequest)) {

        int statusCode = getResponse.getStatusLine().getStatusCode();

        String json = EntityUtils.toString(getResponse.getEntity());

        if (statusCode == 404) {
          return Status.NOT_FOUND;
        }

        if (statusCode != 200) {
          return Status.ERROR;
        }

        document = objectMapper.readValue(json, JSON_OBJECT);
      }

      if (document.get("_rev") == null) {
        return Status.ERROR;
      }

      for (Map.Entry<String, ByteIterator> entry : values.entrySet()) {
        document.put(entry.getKey(), entry.getValue().toString());
      }

      HttpPut putRequest = authorize(new HttpPut(url));

      putRequest.setEntity(new StringEntity(
          objectMapper.writeValueAsString(document),
          ContentType.APPLICATION_JSON));

      try (CloseableHttpResponse putResponse = httpClient.execute(putRequest)) {

        int statusCode = putResponse.getStatusLine().getStatusCode();

        EntityUtils.consume(putResponse.getEntity());

        if (statusCode == 201 || statusCode == 202) {
          return Status.OK;
        }

        if (statusCode == 409) {
          return CONFLICT;
        }

        return Status.ERROR;
      }

    } catch (Exception e) {
      e.printStackTrace();
      return Status.ERROR;
    }
  }

  @Override
  public Status insert(
      String table,
      String key,
      Map<String, ByteIterator> values) {

    try {
      Map<String, String> document = new HashMap<>();

      document.put("_id", key);

      for (Map.Entry<String, ByteIterator> entry : values.entrySet()) {
        document.put(entry.getKey(), entry.getValue().toString());
      }

      HttpPut request = authorize(new HttpPut(documentUrl(key)));

      request.setEntity(new StringEntity(
          objectMapper.writeValueAsString(document),
          ContentType.APPLICATION_JSON));

      try (CloseableHttpResponse response = httpClient.execute(request)) {

        int statusCode = response.getStatusLine().getStatusCode();

        EntityUtils.consume(response.getEntity());

        // 409 means that the key already exists, which is an error for an
        // insert (MongoDB rejects duplicate keys the same way).
        if (statusCode == 201 || statusCode == 202) {
          return Status.OK;
        }

        return Status.ERROR;
      }

    } catch (Exception e) {
      e.printStackTrace();
      return Status.ERROR;
    }
  }

  @Override
  public Status delete(
      String table,
      String key) {

    try {
      String url = documentUrl(key);

      // A delete must name the current revision of the document.
      HttpGet getRequest = authorize(new HttpGet(url));

      Object revision;

      try (CloseableHttpResponse getResponse = httpClient.execute(getRequest)) {

        int statusCode = getResponse.getStatusLine().getStatusCode();

        String json = EntityUtils.toString(getResponse.getEntity());

        if (statusCode == 404) {
          return Status.NOT_FOUND;
        }

        if (statusCode != 200) {
          return Status.ERROR;
        }

        revision = objectMapper.readValue(json, JSON_OBJECT).get("_rev");
      }

      if (revision == null) {
        return Status.ERROR;
      }

      HttpDelete deleteRequest = authorize(new HttpDelete(
          url + "?rev=" + URLEncoder.encode(revision.toString(), "UTF-8")));

      try (CloseableHttpResponse deleteResponse = httpClient.execute(deleteRequest)) {

        int statusCode = deleteResponse.getStatusLine().getStatusCode();

        EntityUtils.consume(deleteResponse.getEntity());

        if (statusCode == 200 || statusCode == 202) {
          return Status.OK;
        }

        if (statusCode == 404) {
          return Status.NOT_FOUND;
        }

        if (statusCode == 409) {
          return CONFLICT;
        }

        return Status.ERROR;
      }

    } catch (Exception e) {
      e.printStackTrace();
      return Status.ERROR;
    }
  }

  /**
   * Creates the benchmark database, or does nothing if it already exists.
   *
   * @throws DBException if CouchDB cannot be reached or refuses the request
   */
  private void createDatabaseIfMissing() throws DBException {

    HttpPut request = authorize(new HttpPut(databaseUrl));

    try (CloseableHttpResponse response = httpClient.execute(request)) {

      int statusCode = response.getStatusLine().getStatusCode();

      String body = EntityUtils.toString(response.getEntity());

      // 201/202: created, 412: already exists (several client threads
      // may try to create it at the same time).
      if (statusCode != 201 && statusCode != 202 && statusCode != 412) {
        throw new DBException("Could not create the CouchDB database "
            + databaseUrl + ": HTTP " + statusCode + " " + body);
      }

    } catch (IOException e) {
      throw new DBException("Could not reach CouchDB at " + databaseUrl, e);
    }
  }

  /**
   * Returns the URL of a document of the benchmark database.
   *
   * @param key the document key
   * @return the document URL
   * @throws UnsupportedEncodingException never, UTF-8 is always supported
   */
  private String documentUrl(String key) throws UnsupportedEncodingException {
    return databaseUrl + "/" + URLEncoder.encode(key, "UTF-8");
  }

  /**
   * Adds the basic authentication header to a request, if credentials are set.
   *
   * @param request the request to authorize
   * @param <T> the request type
   * @return the same request
   */
  private <T extends HttpRequestBase> T authorize(T request) {
    if (authorization != null) {
      request.setHeader("Authorization", authorization);
    }
    return request;
  }

  /**
   * Copies the requested fields of a document into a YCSB record.
   *
   * @param document the document read from CouchDB
   * @param fields the fields to copy, or null for all of them
   * @param target the record to fill
   */
  private static void copyFields(
      Map<String, Object> document,
      Set<String> fields,
      Map<String, ByteIterator> target) {

    for (Map.Entry<String, Object> entry : document.entrySet()) {

      String field = entry.getKey();

      if (field.equals("_id") || field.equals("_rev")) {
        continue;
      }

      if (fields == null || fields.contains(field)) {
        target.put(
            field,
            new StringByteIterator(String.valueOf(entry.getValue())));
      }
    }
  }
}
