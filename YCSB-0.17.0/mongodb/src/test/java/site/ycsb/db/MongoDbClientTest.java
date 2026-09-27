package site.ycsb.db;

import java.util.Properties;

import org.junit.BeforeClass;

import com.mongodb.ConnectionString;
import com.mongodb.client.MongoClient;
import com.mongodb.client.MongoClients;

import site.ycsb.DB;

/**
 * Runs the basic DB test cases against MongoDB.
 */
public class MongoDbClientTest extends AbstractDBTestCases {

  private static Properties properties;

  private static String url;

  @BeforeClass
  public static void setUpBeforeClass() throws Exception {
    properties = loadConfig("mongodb.properties");
    properties.setProperty(MongoDbClient.DATABASE_PROPERTY, TEST_DATABASE);

    url = properties.getProperty(MongoDbClient.URL_PROPERTY, "mongodb://localhost:27017");

    String[] address = new ConnectionString(url).getHosts().get(0).split(":");
    int port = address.length > 1 ? Integer.parseInt(address[1]) : 27017;
    assumeServerIsRunning("MongoDB", address[0], port);
  }

  @Override
  protected DB createDB() throws Exception {
    try (MongoClient mongo = MongoClients.create(url)) {
      mongo.getDatabase(TEST_DATABASE).drop();
    }

    MongoDbClient client = new MongoDbClient();
    client.setProperties(properties);
    client.init();
    return client;
  }
}
