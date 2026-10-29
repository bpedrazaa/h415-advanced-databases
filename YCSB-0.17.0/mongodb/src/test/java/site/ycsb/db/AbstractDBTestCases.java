/*
 * Copyright (c) 2014, Yahoo!, Inc. All rights reserved.
 *
 * Licensed under the Apache License, Version 2.0 (the "License"); you
 * may not use this file except in compliance with the License. You
 * may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
 * implied. See the License for the specific language governing
 * permissions and limitations under the License. See accompanying
 * LICENSE file.
 */
package site.ycsb.db;

import static org.hamcrest.CoreMatchers.is;
import static org.hamcrest.CoreMatchers.notNullValue;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertThat;
import static org.junit.Assert.assertTrue;
import static org.junit.Assume.assumeNoException;

import site.ycsb.ByteArrayByteIterator;
import site.ycsb.ByteIterator;
import site.ycsb.DB;
import site.ycsb.Status;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import java.util.Vector;

/**
 * Basic DB test cases shared by the MongoDB and CouchDB bindings.
 * <p>
 * Subclasses provide a client connected to an empty test database. The
 * connection settings are read from the project's {@code conf/} directory,
 * and the tests are skipped when the database server is not running
 * (start it with {@code uv run bench setup}).
 * </p>
 */
@SuppressWarnings("boxing")
public abstract class AbstractDBTestCases {

  /** Name of the database used by the tests, never the benchmark one. */
  protected static final String TEST_DATABASE = "ycsb_test";

  private DB client;

  /**
   * Creates a client connected to an empty test database.
   *
   * @return an initialized client
   * @throws Exception if the database cannot be reset or reached
   */
  protected abstract DB createDB() throws Exception;

  @Before
  public void setUp() throws Exception {
    client = createDB();
  }

  @After
  public void tearDown() throws Exception {
    if (client != null) {
      client.cleanup();
    }
  }

  /**
   * Test method for {@link DB#insert}, {@link DB#read}, and {@link DB#delete} .
   */
  @Test
  public void testInsertReadDelete() {
    final DB client = getDB();

    final String table = getClass().getSimpleName();
    final String id = "delete";

    HashMap<String, ByteIterator> inserted =
        new HashMap<String, ByteIterator>();
    inserted.put("a", new ByteArrayByteIterator(new byte[] { 1, 2, 3, 4 }));
    Status result = client.insert(table, id, inserted);
    assertThat("Insert did not return success (0).", result, is(Status.OK));

    HashMap<String, ByteIterator> read = new HashMap<String, ByteIterator>();
    Set<String> keys = Collections.singleton("a");
    result = client.read(table, id, keys, read);
    assertThat("Read did not return success (0).", result, is(Status.OK));
    for (String key : keys) {
      ByteIterator iter = read.get(key);

      assertThat("Did not read the inserted field: " + key, iter,
          notNullValue());
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 1)));
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 2)));
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 3)));
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 4)));
      assertFalse(iter.hasNext());
    }

    result = client.delete(table, id);
    assertThat("Delete did not return success (0).", result, is(Status.OK));

    read.clear();
    result = client.read(table, id, null, read);
    assertThat("Read, after delete, did not return not found (1).", result,
        is(Status.NOT_FOUND));
    assertThat("Found the deleted fields.", read.size(), is(0));

    result = client.delete(table, id);
    assertThat("Delete did not return not found (1).", result, is(Status.NOT_FOUND));
  }

  /**
   * Test method for {@link DB#insert}, {@link DB#read}, and {@link DB#update} .
   */
  @Test
  public void testInsertReadUpdate() {
    DB client = getDB();

    final String table = getClass().getSimpleName();
    final String id = "update";

    HashMap<String, ByteIterator> inserted =
        new HashMap<String, ByteIterator>();
    inserted.put("a", new ByteArrayByteIterator(new byte[] { 1, 2, 3, 4 }));
    Status result = client.insert(table, id, inserted);
    assertThat("Insert did not return success (0).", result, is(Status.OK));

    HashMap<String, ByteIterator> read = new HashMap<String, ByteIterator>();
    Set<String> keys = Collections.singleton("a");
    result = client.read(table, id, keys, read);
    assertThat("Read did not return success (0).", result, is(Status.OK));
    for (String key : keys) {
      ByteIterator iter = read.get(key);

      assertThat("Did not read the inserted field: " + key, iter,
          notNullValue());
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 1)));
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 2)));
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 3)));
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 4)));
      assertFalse(iter.hasNext());
    }

    HashMap<String, ByteIterator> updated = new HashMap<String, ByteIterator>();
    updated.put("a", new ByteArrayByteIterator(new byte[] { 5, 6, 7, 8 }));
    result = client.update(table, id, updated);
    assertThat("Update did not return success (0).", result, is(Status.OK));

    read.clear();
    result = client.read(table, id, null, read);
    assertThat("Read, after update, did not return success (0).", result, is(Status.OK));
    for (String key : keys) {
      ByteIterator iter = read.get(key);

      assertThat("Did not read the inserted field: " + key, iter,
          notNullValue());
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 5)));
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 6)));
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 7)));
      assertTrue(iter.hasNext());
      assertThat(iter.nextByte(), is(Byte.valueOf((byte) 8)));
      assertFalse(iter.hasNext());
    }
  }

  /**
   * Test method for {@link DB#update} on a missing record.
   */
  @Test
  public void testUpdateMissingRecord() {
    HashMap<String, ByteIterator> updated = new HashMap<String, ByteIterator>();
    updated.put("a", new ByteArrayByteIterator(new byte[] { 1 }));
    Status result = getDB().update(getClass().getSimpleName(), "missing", updated);
    assertThat("Update of a missing record did not return not found (1).",
        result, is(Status.NOT_FOUND));
  }

  /**
   * Test method for {@link DB#scan}.
   */
  @Test
  public void testScan() {
    final DB client = getDB();

    final String table = getClass().getSimpleName();

    // Insert a bunch of documents.
    for (int i = 0; i < 100; ++i) {
      HashMap<String, ByteIterator> inserted =
          new HashMap<String, ByteIterator>();
      inserted.put("a", new ByteArrayByteIterator(new byte[] {
          (byte) (i & 0xFF), (byte) (i >> 8 & 0xFF), (byte) (i >> 16 & 0xFF),
          (byte) (i >> 24 & 0xFF) }));
      Status result = client.insert(table, padded(i), inserted);
      assertThat("Insert did not return success (0).", result, is(Status.OK));
    }

    Set<String> keys = Collections.singleton("a");
    Vector<HashMap<String, ByteIterator>> results =
        new Vector<HashMap<String, ByteIterator>>();
    Status result = client.scan(table, "00050", 5, null, results);
    assertThat("Read did not return success (0).", result, is(Status.OK));
    assertThat(results.size(), is(5));
    for (int i = 0; i < 5; ++i) {
      Map<String, ByteIterator> read = results.get(i);
      for (String key : keys) {
        ByteIterator iter = read.get(key);

        assertThat("Did not read the inserted field: " + key, iter,
            notNullValue());
        assertTrue(iter.hasNext());
        assertThat(iter.nextByte(), is(Byte.valueOf((byte) ((i + 50) & 0xFF))));
        assertTrue(iter.hasNext());
        assertThat(iter.nextByte(),
            is(Byte.valueOf((byte) ((i + 50) >> 8 & 0xFF))));
        assertTrue(iter.hasNext());
        assertThat(iter.nextByte(),
            is(Byte.valueOf((byte) ((i + 50) >> 16 & 0xFF))));
        assertTrue(iter.hasNext());
        assertThat(iter.nextByte(),
            is(Byte.valueOf((byte) ((i + 50) >> 24 & 0xFF))));
        assertFalse(iter.hasNext());
      }
    }
  }

  /**
   * Gets the test DB.
   *
   * @return The test DB.
   */
  protected DB getDB() {
    return client;
  }

  /**
   * Skips the tests if nothing listens on the given address.
   *
   * @param name
   *          The database name, for the skip message.
   * @param host
   *          The database host.
   * @param port
   *          The database port.
   */
  protected static void assumeServerIsRunning(String name, String host, int port) {
    try (Socket socket = new Socket()) {
      socket.connect(new InetSocketAddress(host, port), 1000);
    } catch (IOException connectFailed) {
      assumeNoException(name + " is not running on " + host + ":" + port
          + ". Skipping tests.", connectFailed);
    }
  }

  /**
   * Loads a connection file of the project's {@code conf/} directory.
   *
   * @param fileName
   *          The file name, e.g. {@code mongodb.properties}.
   * @return The properties, empty if the file does not exist.
   * @throws IOException
   *           If the file cannot be read.
   */
  protected static Properties loadConfig(String fileName) throws IOException {
    Properties properties = new Properties();
    // Maven runs the tests from the module directory: YCSB-0.17.0/<module>.
    File file = new File("../../conf", fileName);
    if (file.isFile()) {
      try (InputStream in = new FileInputStream(file)) {
        properties.load(in);
      }
    }
    return properties;
  }

  /**
   * Creates a zero padded integer.
   *
   * @param i
   *          The integer to padd.
   * @return The padded integer.
   */
  private String padded(int i) {
    String result = String.valueOf(i);
    while (result.length() < 5) {
      result = "0" + result;
    }
    return result;
  }

}
