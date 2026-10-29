# CouchDB binding

YCSB client for Apache CouchDB, written for this project on top of the CouchDB
HTTP API with Apache HttpClient and Jackson (`site.ycsb.db.CouchDbClient`,
binding name `couchdb`).

## Data model

- All records go to the configured database: CouchDB has no collections, so the
  YCSB table name is ignored.
- The record key is the document `_id`; every field is stored as a string.
- The database is created when the client starts, if it does not exist yet.

## Differences with MongoDB that show in the results

- **Update** — CouchDB has no partial update. An update reads the document to get
  its revision (`_rev`), then writes the whole document back: two HTTP round
  trips, where MongoDB needs one.
- **Conflicts** — if another client thread changed the document between these two
  requests, CouchDB refuses the write (HTTP 409). The client reports it as the
  status `CONFLICT` (`[UPDATE], Return=CONFLICT` in the YCSB output) instead of
  retrying. This only happens with several threads (`-threads`).
- **Scan** — uses `_all_docs?include_docs=true&startkey=...&limit=...`, which is
  sorted by `_id`.
- **Durability** — CouchDB syncs every write to disk before answering.

## Properties

| Property | Default | Description |
|---|---|---|
| `couchdb.url` | `http://localhost:5984` | Base URL of the server |
| `couchdb.database` | `ycsb` | Database holding the benchmark documents |
| `couchdb.username` | none | User for HTTP basic authentication (no authentication if unset) |
| `couchdb.password` | empty | Password for HTTP basic authentication |

The values used by the benchmark are in `../../conf/couchdb.properties`.

## Tests

`mvn test -pl site.ycsb:couchdb-binding -am` runs the basic operations against
the CouchDB of `docker/docker-compose.yml`, in a separate `ycsb_test` database
that is deleted before each test (which also tests its automatic creation).
The tests are skipped when CouchDB is not running.
