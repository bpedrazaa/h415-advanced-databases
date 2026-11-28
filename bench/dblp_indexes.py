"""Secondary indexes of the DBLP queries: definition, removal, timed build.

Each index is built alone and timed from its creation until it can answer
(MongoDB: createIndex returns once the index is built; CouchDB: a view
query waits for the view to be up to date).

  logical index  MongoDB                  CouchDB
  author         author_1 (multikey)      view by_author (key: each author, _count)
  type_year      type_1_year_1            Mango JSON index type_year [type, year]
                                          and view by_type_year (key: [type, year])
  year           year_1                   view by_year (key: year, _count)
  venue          (none: MongoDB groups    view by_venue (key: journal or booktitle, _count)
                 at query time, an index
                 on an expression is not
                 possible)

Every CouchDB index is a design document of its own, so that each is built
and timed separately. Views are written in JavaScript (the default query
server); _count is the built-in (Erlang) reduce.
"""

import threading
import time

from dblp import common

MONGO_INDEXES = {
    "author": [("author", 1)],
    "type_year": [("type", 1), ("year", 1)],
    "year": [("year", 1)],
}

# JavaScript map functions of the views. Authors are emitted once per
# publication even if listed twice, like the other definitions of the queries.
COUCH_VIEWS = {
    "by_author": ("author", """function (doc) {
  if (doc.author) {
    var seen = {};
    for (var i = 0; i < doc.author.length; i++) {
      var author = doc.author[i];
      if (!seen.hasOwnProperty(author)) {
        seen[author] = true;
        emit(author, null);
      }
    }
  }
}""", "_count"),
    "by_type_year": ("type_year", """function (doc) {
  if (typeof doc.year === 'number') {
    emit([doc.type, doc.year], null);
  }
}""", None),
    "by_year": ("year", """function (doc) {
  if (typeof doc.year === 'number') {
    emit(doc.year, null);
  }
}""", "_count"),
    "by_venue": ("venue", """function (doc) {
  var venue = doc.journal || doc.booktitle;
  if (venue) {
    emit(venue, null);
  }
}""", "_count"),
}
COUCH_MANGO = {"type_year": ["type", "year"]}


# ---------------------------------------------------------------------------
# MongoDB


def mongo_drop(target):
    target.collection.drop_indexes()  # every index but _id


def mongo_build(target, on_start=None):
    """Builds each index; yields (logical name, implementation, seconds, bytes)."""
    for name, keys in MONGO_INDEXES.items():
        if on_start:
            on_start(name, "_".join(f"{field}_{order}" for field, order in keys))
        started = time.perf_counter()
        index = target.collection.create_index(keys)
        elapsed = time.perf_counter() - started
        size = target.collection.database.command("collStats", target.collection.name)["indexSizes"][index]
        yield name, index, elapsed, size


# ---------------------------------------------------------------------------
# CouchDB


def couch_design_documents(target):
    rows = target._get("_design_docs")["rows"]
    return [(row["id"], row["value"]["rev"]) for row in rows]


def couch_drop(target):
    """Deletes every design document (views and Mango indexes), then the
    index files they leave behind (_view_cleanup)."""
    for ddoc, rev in couch_design_documents(target):
        response = target.couch.request("DELETE", f"{target.db}/{target.couch.db_path(ddoc)}",
                                        params={"rev": rev})
        if response.status_code not in (200, 202):
            raise RuntimeError(f"could not delete {ddoc}: HTTP {response.status_code}")
    response = target.couch.request("POST", f"{target.db}/_view_cleanup",
                                    headers={"Content-Type": "application/json"})
    if response.status_code not in (200, 202):
        raise RuntimeError(f"_view_cleanup: HTTP {response.status_code}")


def couch_task_progress(target, kind, design_document=None):
    """Mean progress (%) of the CouchDB tasks of a kind (indexer,
    database_compaction, view_compaction) on this database, or None."""
    tasks = [t for t in target.couch.request("GET", "_active_tasks").json()
             if t.get("type") == kind and target.db in t.get("database", "")
             and (design_document is None or t.get("design_document") == design_document)]
    return sum(t.get("progress", 0) for t in tasks) / len(tasks) if tasks else None


def couch_wait(target, ddoc, view, item=None):
    """Returns once the view is up to date.

    A view query waits for its index to be up to date, but CouchDB answers
    500 "timeout" after its request timeout ([fabric] request_timeout, 60 s):
    the indexer goes on in the background, and the query is sent again.
    With item, the progress of the indexer is reported meanwhile.
    """
    done = threading.Event()

    def report():
        while not done.wait(2):
            percent = couch_task_progress(target, "indexer", f"_design/{ddoc}")
            if percent is not None:
                common.progress(item, percent, 100)

    reporter = threading.Thread(target=report, daemon=True) if item else None
    if reporter:
        reporter.start()
    try:
        while True:
            response = target.couch.request("GET", f"{target.db}/_design/{ddoc}/_view/{view}",
                                            params={"limit": 0}, timeout=24 * 3600)
            if response.status_code == 200:
                return
            if response.status_code != 500 or response.json().get("error") != "timeout":
                raise RuntimeError(f"view {ddoc}: HTTP {response.status_code} {response.text[:300]}")
    finally:
        done.set()


def couch_size(target, ddoc):
    info = target._get(f"_design/{ddoc}/_info")["view_index"]
    return info["sizes"]["file"]


def couch_indexes():
    """(design document, view, logical name, implementation) of every index."""
    for name in COUCH_MANGO:
        yield name, name, name, "mango"
    for view, (name, _, _) in COUCH_VIEWS.items():
        yield view, view, name, "view"


def couch_build(target, on_start=None):
    """Builds each index; yields (logical name, implementation, seconds, bytes)."""
    item = lambda name, implementation: f"build/{name}/{implementation}" if on_start else None
    for name, fields in COUCH_MANGO.items():
        if on_start:
            on_start(name, "mango")
        started = time.perf_counter()
        response = target.couch.request("POST", f"{target.db}/_index", json={
            "index": {"fields": fields}, "ddoc": name, "name": name, "type": "json"})
        if response.status_code != 200:
            raise RuntimeError(f"Mango index {name}: HTTP {response.status_code} {response.text}")
        couch_wait(target, name, name, item(name, "mango"))
        yield name, "mango", time.perf_counter() - started, couch_size(target, name)

    for view, (name, map_function, reduce_function) in COUCH_VIEWS.items():
        definition = {"map": map_function}
        if reduce_function:
            definition["reduce"] = reduce_function
        if on_start:
            on_start(name, "view")
        started = time.perf_counter()
        response = target.couch.request("PUT", f"{target.db}/_design/{view}", json={
            "language": "javascript", "views": {view: definition}})
        if response.status_code not in (201, 202):
            raise RuntimeError(f"view {view}: HTTP {response.status_code} {response.text}")
        couch_wait(target, view, view, item(name, "view"))
        yield name, "view", time.perf_counter() - started, couch_size(target, view)


def couch_refresh(target):
    """Brings every index up to date, e.g. after writes (CouchDB updates its
    indexes when they are queried, not when documents are written)."""
    for ddoc, view, _, _ in couch_indexes():
        couch_wait(target, ddoc, view)


# ---------------------------------------------------------------------------
# PostgreSQL
#
# One index per logical index, built alone like the others. The GIN index on
# the author array answers the containment of the author and coauthors
# queries; the B-trees answer the filters, the groupings and the top venues.

POSTGRES_INDEXES = {
    "author": ("authors_gin", "CREATE INDEX {name} ON {table} USING gin ((doc->'author'))"),
    "type_year": ("type_year_btree", "CREATE INDEX {name} ON {table} (type, year)"),
    "year": ("year_btree", "CREATE INDEX {name} ON {table} (year)"),
    "venue": ("venue_btree", "CREATE INDEX {name} ON {table} (venue)"),
}


def postgres_index_names(target):
    """Logical name -> index name, as declared above."""
    return {logical: name for logical, (name, _) in POSTGRES_INDEXES.items()}


def postgres_drop(target):
    for name in postgres_index_names(target).values():
        target.conn.execute(f'DROP INDEX IF EXISTS "{name}"')


def postgres_build(target, on_start=None):
    for logical, (name, statement) in POSTGRES_INDEXES.items():
        if on_start:
            on_start(logical, name)
        started = time.perf_counter()
        target.conn.execute(statement.format(name=name, table=target.table))
        elapsed = time.perf_counter() - started
        size = target.conn.execute("SELECT pg_relation_size(%s)", (name,)).fetchone()[0]
        yield logical, name, elapsed, size


def postgres_secondary(target):
    rows = target.conn.execute(
        "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema() "
        "AND tablename = %s AND indexname <> %s",
        (target.table, f"{target.table}_pkey")).fetchall()
    return [row[0] for row in rows]


def postgres_compact(target, item=None):
    target.conn.execute(f"VACUUM (FULL, ANALYZE) {target.table}")


def postgres_sizes(target):
    present = set(postgres_secondary(target))
    rows = [("data", "table", target.conn.execute(
        "SELECT pg_relation_size(%s)", (target.table,)).fetchone()[0], None)]
    primary = f"{target.table}_pkey"
    rows.append(("_id", primary, target.conn.execute(
        "SELECT pg_relation_size(%s)", (primary,)).fetchone()[0], None))
    for logical, name in postgres_index_names(target).items():
        if name in present:
            rows.append((logical, name, target.conn.execute(
                "SELECT pg_relation_size(%s)", (name,)).fetchone()[0], None))
    return rows


# ---------------------------------------------------------------------------
# Dispatch


def drop(target):
    if target.name == "postgres":
        return postgres_drop(target)
    (mongo_drop if target.name == "mongodb" else couch_drop)(target)


def build(target, on_start=None):
    """on_start(name, implementation) is called before each build."""
    if target.name == "postgres":
        return postgres_build(target, on_start)
    return (mongo_build if target.name == "mongodb" else couch_build)(target, on_start)


def secondary_indexes(target):
    """Names of the secondary indexes present (should be empty after drop)."""
    if target.name == "postgres":
        return postgres_secondary(target)
    if target.name == "mongodb":
        return [name for name in target.collection.index_information() if name != "_id_"]
    return [ddoc for ddoc, _ in couch_design_documents(target)]



# ---------------------------------------------------------------------------
# Compaction and disk usage
#
# Sizes are measured after an explicit compaction, so that they do not depend
# on the history of the files (CouchDB appends every change; WiredTiger keeps
# freed space). Each row: (name, implementation, file bytes, logical bytes),
# name being "data" for the documents, "_id" for the primary index (MongoDB;
# in CouchDB it is in the database file) or the logical index name.

COMPACTION_POLL = 1.0


def mongo_index_names():
    """MongoDB index name (author_1...) -> logical name."""
    names = {"_id_": "_id"}
    for name, keys in MONGO_INDEXES.items():
        names["_".join(f"{field}_{order}" for field, order in keys)] = name
    return names


def mongo_compact(target):
    """Compacts the collection and its indexes (blocks until done)."""
    target.collection.database.command("compact", target.collection.name)


def mongo_sizes(target):
    stats = target.collection.database.command("collStats", target.collection.name)
    names = mongo_index_names()
    rows = [("data", "collection", stats["storageSize"], stats["size"])]
    for index, size in sorted(stats["indexSizes"].items()):
        rows.append((names.get(index, index), index, size, None))
    return rows


def _couch_wait_compaction(target, info_path, running, report=None):
    """Waits for a compaction to start (it may already be over for a small
    file), then to end; report(percent) is called meanwhile."""
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and not running(target._get(info_path)):
        time.sleep(0.2)
    while running(target._get(info_path)):
        if report:
            report()
        time.sleep(COMPACTION_POLL)


def couch_compact(target, item=None):
    """Compacts the database, then the index of every design document."""
    headers = {"Content-Type": "application/json"}
    ddocs = [ddoc.split("/", 1)[1] for ddoc, _ in couch_design_documents(target)]
    stages = 1 + len(ddocs)

    def reporter(stage, kind, design_document=None):
        if not item:
            return None

        def report():
            percent = couch_task_progress(target, kind, design_document) or 0
            common.progress(item, stage + percent / 100, stages)
        return report

    response = target.couch.request("POST", f"{target.db}/_compact", headers=headers)
    if response.status_code != 202:
        raise RuntimeError(f"_compact: HTTP {response.status_code} {response.text[:300]}")
    _couch_wait_compaction(target, "", lambda info: info["compact_running"],
                           reporter(0, "database_compaction"))
    for stage, name in enumerate(ddocs, start=1):
        response = target.couch.request("POST", f"{target.db}/_compact/{name}", headers=headers)
        if response.status_code != 202:
            raise RuntimeError(f"_compact/{name}: HTTP {response.status_code} {response.text[:300]}")
        _couch_wait_compaction(target, f"_design/{name}/_info",
                               lambda info: info["view_index"]["compact_running"],
                               reporter(stage, "view_compaction", f"_design/{name}"))


def couch_sizes(target):
    info = target._get("")
    rows = [("data", "database", info["sizes"]["file"], info["sizes"]["external"])]
    present = {ddoc.split("/", 1)[1] for ddoc, _ in couch_design_documents(target)}
    for ddoc, _, name, implementation in couch_indexes():
        if ddoc in present:
            index = target._get(f"_design/{ddoc}/_info")["view_index"]
            rows.append((name, implementation, index["sizes"]["file"], index["sizes"]["active"]))
    return rows


def compact(target, item=None):
    """Compacts data and indexes; returns the seconds it took."""
    started = time.perf_counter()
    if target.name == "postgres":
        postgres_compact(target, item)
    elif target.name == "mongodb":
        mongo_compact(target)
    else:
        couch_compact(target, item)
    if item:
        common.progress(item, 1, 1)
    return time.perf_counter() - started


def sizes(target):
    if target.name == "postgres":
        return postgres_sizes(target)
    return (mongo_sizes if target.name == "mongodb" else couch_sizes)(target)
