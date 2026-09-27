package site.ycsb.db;

import java.util.HashMap;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import java.util.Vector;

import org.bson.Document;

import com.mongodb.client.FindIterable;
import com.mongodb.client.MongoClient;
import com.mongodb.client.MongoClients;
import com.mongodb.client.MongoCollection;
import com.mongodb.client.MongoDatabase;
import com.mongodb.client.result.DeleteResult;
import com.mongodb.client.result.UpdateResult;

import site.ycsb.ByteIterator;
import site.ycsb.DB;
import site.ycsb.DBException;
import site.ycsb.Status;
import site.ycsb.StringByteIterator;

import static com.mongodb.client.model.Filters.eq;
import static com.mongodb.client.model.Filters.gte;
import static com.mongodb.client.model.Sorts.ascending;

/**
 * YCSB client for MongoDB.
 *
 * <p>Each YCSB table is stored as a collection of the configured database.
 * The record key is used as the document {@code _id} and every field is
 * stored as a string.</p>
 */
public class MongoDbClient extends DB {

  /** Connection string of the MongoDB server (credentials included). */
  public static final String URL_PROPERTY = "mongodb.url";

  /** Name of the database holding the benchmark collections. */
  public static final String DATABASE_PROPERTY = "mongodb.database";

  private MongoClient mongoClient;

  private MongoDatabase database;

  @Override
  public void init() throws DBException {

    Properties properties = getProperties();

    String url = properties.getProperty(
        URL_PROPERTY,
        "mongodb://localhost:27017");

    String databaseName = properties.getProperty(
        DATABASE_PROPERTY,
        "ycsb");

    try {

      mongoClient = MongoClients.create(url);

      database = mongoClient.getDatabase(databaseName);

    } catch (Exception e) {

      throw new DBException("Could not create the MongoDB client for " + url, e);
    }
  }

  @Override
  public void cleanup() throws DBException {

    if (mongoClient != null) {

      mongoClient.close();
    }
  }

  @Override
  public Status read(
      String table,
      String key,
      Set<String> fields,
      Map<String, ByteIterator> result) {

    try {

      MongoCollection<Document> collection = database.getCollection(table);

      Document document = collection
          .find(eq("_id", key))
          .first();

      if (document == null) {
        return Status.NOT_FOUND;
      }

      copyFields(document, fields, result);

      return Status.OK;

    } catch (Exception e) {

      e.printStackTrace();

      return Status.ERROR;
    }
  }

  @Override
  public Status scan(
      String table,
      String startkey,
      int recordcount,
      Set<String> fields,
      Vector<HashMap<String, ByteIterator>> result) {

    try {

      MongoCollection<Document> collection = database.getCollection(table);

      // Sorting on _id returns the records that follow startkey in key order,
      // which is what YCSB expects (and what CouchDB's _all_docs returns).
      FindIterable<Document> documents = collection
          .find(gte("_id", startkey))
          .sort(ascending("_id"))
          .limit(recordcount);

      for (Document document : documents) {

        HashMap<String, ByteIterator> record = new HashMap<>();

        copyFields(document, fields, record);

        result.add(record);
      }

      return Status.OK;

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

      MongoCollection<Document> collection = database.getCollection(table);

      Document updateDocument = new Document();

      for (Map.Entry<String, ByteIterator> entry : values.entrySet()) {

        updateDocument.put(
            entry.getKey(),
            entry.getValue().toString());
      }

      UpdateResult result = collection.updateOne(
          eq("_id", key),
          new Document("$set", updateDocument));

      if (result.getMatchedCount() == 0) {
        return Status.NOT_FOUND;
      }

      return Status.OK;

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

      MongoCollection<Document> collection = database.getCollection(table);

      Document document = new Document("_id", key);

      for (Map.Entry<String, ByteIterator> entry : values.entrySet()) {

        document.put(
            entry.getKey(),
            entry.getValue().toString());
      }

      collection.insertOne(document);

      return Status.OK;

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

      MongoCollection<Document> collection = database.getCollection(table);

      DeleteResult result = collection.deleteOne(
          eq("_id", key));

      if (result.getDeletedCount() == 0) {
        return Status.NOT_FOUND;
      }

      return Status.OK;

    } catch (Exception e) {

      e.printStackTrace();

      return Status.ERROR;
    }
  }

  /**
   * Copies the requested fields of a document into a YCSB record.
   *
   * @param document the document read from MongoDB
   * @param fields the fields to copy, or null for all of them
   * @param target the record to fill
   */
  private static void copyFields(
      Document document,
      Set<String> fields,
      Map<String, ByteIterator> target) {

    for (Map.Entry<String, Object> entry : document.entrySet()) {

      String field = entry.getKey();

      if (field.equals("_id")) {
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
