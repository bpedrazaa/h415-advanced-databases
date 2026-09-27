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

import time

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


def mongo_build(target):
    """Builds each index; yields (logical name, implementation, seconds, bytes)."""
    for name, keys in MONGO_INDEXES.items():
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


def couch_wait(target, ddoc, view):
    """Returns once the view is up to date.

    A view query waits for its index to be up to date, but CouchDB answers
    500 "timeout" after its request timeout ([fabric] request_timeout, 60 s):
    the indexer goes on in the background, and the query is sent again.
    """
    while True:
        response = target.couch.request("GET", f"{target.db}/_design/{ddoc}/_view/{view}",
                                        params={"limit": 0}, timeout=24 * 3600)
        if response.status_code == 200:
            return
        if response.status_code != 500 or response.json().get("error") != "timeout":
            raise RuntimeError(f"view {ddoc}: HTTP {response.status_code} {response.text[:300]}")


def couch_size(target, ddoc):
    info = target._get(f"_design/{ddoc}/_info")["view_index"]
    return info["sizes"]["file"]


def couch_indexes():
    """(design document, view, logical name, implementation) of every index."""
    for name in COUCH_MANGO:
        yield name, name, name, "mango"
    for view, (name, _, _) in COUCH_VIEWS.items():
        yield view, view, name, "view"


def couch_build(target):
    """Builds each index; yields (logical name, implementation, seconds, bytes)."""
    for name, fields in COUCH_MANGO.items():
        started = time.perf_counter()
        response = target.couch.request("POST", f"{target.db}/_index", json={
            "index": {"fields": fields}, "ddoc": name, "name": name, "type": "json"})
        if response.status_code != 200:
            raise RuntimeError(f"Mango index {name}: HTTP {response.status_code} {response.text}")
        couch_wait(target, name, name)
        yield name, "mango", time.perf_counter() - started, couch_size(target, name)

    for view, (name, map_function, reduce_function) in COUCH_VIEWS.items():
        definition = {"map": map_function}
        if reduce_function:
            definition["reduce"] = reduce_function
        started = time.perf_counter()
        response = target.couch.request("PUT", f"{target.db}/_design/{view}", json={
            "language": "javascript", "views": {view: definition}})
        if response.status_code not in (201, 202):
            raise RuntimeError(f"view {view}: HTTP {response.status_code} {response.text}")
        couch_wait(target, view, view)
        yield name, "view", time.perf_counter() - started, couch_size(target, view)


def couch_refresh(target):
    """Brings every index up to date, e.g. after writes (CouchDB updates its
    indexes when they are queried, not when documents are written)."""
    for ddoc, view, _, _ in couch_indexes():
        couch_wait(target, ddoc, view)


def drop(target):
    (mongo_drop if target.name == "mongodb" else couch_drop)(target)


def build(target):
    return (mongo_build if target.name == "mongodb" else couch_build)(target)


def secondary_indexes(target):
    """Names of the secondary indexes present (should be empty after drop)."""
    if target.name == "mongodb":
        return [name for name in target.collection.index_information() if name != "_id_"]
    return [ddoc for ddoc, _ in couch_design_documents(target)]

