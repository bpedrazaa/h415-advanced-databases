package site.ycsb.db;

import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.Properties;

import org.apache.http.client.methods.CloseableHttpResponse;
import org.apache.http.client.methods.HttpDelete;
import org.apache.http.impl.client.CloseableHttpClient;
import org.apache.http.impl.client.HttpClients;
import org.apache.http.util.EntityUtils;
import org.junit.BeforeClass;

import site.ycsb.DB;

/**
 * Runs the basic DB test cases against CouchDB.
 *
 * <p>The test database is deleted before each test, so these tests also
 * check that the client creates its database when it is missing.</p>
 */
public class CouchDbClientTest extends AbstractDBTestCases {

  private static Properties properties;

  private static String databaseUrl;

  @BeforeClass
  public static void setUpBeforeClass() throws Exception {
    properties = loadConfig("couchdb.properties");
    properties.setProperty(CouchDbClient.DATABASE_PROPERTY, TEST_DATABASE);

    URL server = new URL(properties.getProperty(CouchDbClient.URL_PROPERTY, "http://localhost:5984"));
    databaseUrl = server.toString().replaceAll("/$", "") + "/" + TEST_DATABASE;

    assumeServerIsRunning("CouchDB", server.getHost(),
        server.getPort() == -1 ? server.getDefaultPort() : server.getPort());
  }

  @Override
  protected DB createDB() throws Exception {
    HttpDelete request = new HttpDelete(databaseUrl);
    String username = properties.getProperty(CouchDbClient.USERNAME_PROPERTY);
    if (username != null) {
      String credentials = username + ":" + properties.getProperty(CouchDbClient.PASSWORD_PROPERTY, "");
      request.setHeader("Authorization", "Basic "
          + Base64.getEncoder().encodeToString(credentials.getBytes(StandardCharsets.UTF_8)));
    }
    try (CloseableHttpClient http = HttpClients.createDefault();
         CloseableHttpResponse response = http.execute(request)) {
      EntityUtils.consume(response.getEntity());
    }

    CouchDbClient client = new CouchDbClient();
    client.setProperties(properties);
    client.init();
    return client;
  }
}
