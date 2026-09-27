# MongoDB binding

YCSB client for MongoDB, written for this project with the synchronous Java
driver 5.x (`site.ycsb.db.MongoDbClient`, binding name `mongodb`).

## Data model

- Each YCSB table is a collection of the configured database (`usertable` by default).
- The record key is the document `_id`; every field is stored as a string.
- `update` is a single `updateOne` with `$set` (one round trip).
- `scan` returns the records whose `_id` is >= the start key, sorted by `_id`.
- MongoDB creates the database and the collection on the first insert.

## Properties

| Property | Default | Description |
|---|---|---|
| `mongodb.url` | `mongodb://localhost:27017` | Connection string, credentials and options included |
| `mongodb.database` | `ycsb` | Database holding the benchmark collections |

The values used by the benchmark are in `../../conf/mongodb.properties`. Its
connection string sets `journal=true`, so that a write is acknowledged only
once it is in the on-disk journal, as CouchDB does.

## Tests

`mvn test -pl site.ycsb:mongodb-binding -am` runs the basic operations against
the MongoDB of `docker/docker-compose.yml`, in a separate `ycsb_test` database.
The tests are skipped when MongoDB is not running.
