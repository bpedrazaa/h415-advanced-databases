"""The DBLP queries, for MongoDB (pymongo), CouchDB (HTTP, requests) and PostgreSQL.

Every query has the same meaning in the three databases and returns the same
normalized result, whose signature (count + digest) is compared with the
expected one, computed from the JSON Lines file (bench/dblp_params.py):

  point_read        the document with a given _id
  author_search     the publications of an author (full documents)
  year_type_filter  the publications of a type between two years (full documents)
  per_year          number of publications per year
  top_venues        the 20 venues (journal, else booktitle) with most publications
  top_authors       the 20 authors with most publications
  coauthors         the co-authors of an author, with their number of joint publications

Top lists are sorted by count, then by name (code point order), and ties are
therefore resolved identically everywhere.

Variants (how a query is answered):

  MongoDB   primary (point_read, _id index), noindex, index: the same query,
            without or with the secondary indexes of bench/dblp_indexes.py;
            the query planner chooses.
  CouchDB   primary (point_read: GET /db/id), noindex (Mango _find without
            index: a scan of every document), mango (Mango _find with a JSON
            index), view (MapReduce views with the built-in _count reduce).
            Aggregations have no noindex/mango variant: Mango cannot count,
            only a view can. Mango JSON indexes cannot index the elements of
            an array: author queries have no mango variant.
"""

import hashlib
import heapq
import json
import os
from collections import Counter

from dblp import common

QUERIES = ("point_read", "author_search", "year_type_filter", "per_year",
           "top_venues", "top_authors", "coauthors")
TOP = 20
# Mango returns 25 documents by default; the queries want all of them.
MANGO_LIMIT = 1_000_000_000
VIEW_PAGE = 100_000
SCAN_TIMEOUT = 3600


# ---------------------------------------------------------------------------
# Result signatures


def _digest(value):
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def signature(query, result):
    """{"count", "digest"} of a normalized result.

    point_read, author_search, year_type_filter: list of documents (their ids
    are compared); per_year, coauthors: {key: count}; top_*: [[key, count]].
    """
    if query in ("point_read", "author_search", "year_type_filter"):
        ids = sorted(document["_id"] for document in result)
        return {"count": len(ids), "digest": _digest(ids)}
    if query in ("per_year", "coauthors"):
        items = sorted(result.items())
        return {"count": len(items), "digest": _digest(items)}
    if query in ("top_venues", "top_authors"):
        return {"count": len(result), "digest": _digest([list(item) for item in result])}
    raise ValueError(f"unknown query {query}")


def top(counts, n=TOP):
    """The n (key, count) pairs with the highest counts, ties by key."""
    return [[key, value] for key, value in
            heapq.nsmallest(n, counts, key=lambda item: (-item[1], item[0]))]


def venue(document):
    # journal, else booktitle ("" never occurs in the dump; MongoDB's $ifNull
    # and the JavaScript || of the CouchDB view would differ on it).
    return document.get("journal") or document.get("booktitle")


def coauthor_counts(documents, author):
    counts = Counter()
    for document in documents:
        counts.update(a for a in set(document.get("author", ())) if a != author)
    return dict(counts)


# ---------------------------------------------------------------------------
# MongoDB


class MongoDB:
    name = "mongodb"

    def __init__(self, database, collection="publications"):
        from pymongo import MongoClient
        user, password = common.credentials(common.MONGO_USER_VAR, common.MONGO_PASSWORD_VAR)
        host = os.environ.get("MONGO_HOST", "mongodb:27017")
        # Same durability as part A and the loads: journaled writes.
        self.client = MongoClient(f"mongodb://{host}/", username=user, password=password,
                                  authSource="admin", w=1, journal=True)
        self.collection = self.client[database][collection]

    @staticmethod
    def variants(query, indexed):
        if query == "point_read":
            return ["primary"]
        return ["index" if indexed else "noindex"]

    def run(self, query, variant, parameter):
        return getattr(self, query)(parameter)

    # Queries (the variant does not change them: the indexes do).

    def point_read(self, p):
        document = self.collection.find_one({"_id": p["id"]})
        return [document] if document else []

    def author_search(self, p):
        return list(self.collection.find(self.author_filter(p)))

    def year_type_filter(self, p):
        return list(self.collection.find(self.year_type_query(p)))

    def per_year(self, p):
        return {row["_id"]: row["n"] for row in self.collection.aggregate(self.PER_YEAR)
                if row["_id"] is not None}

    def top_venues(self, p):
        return [[row["_id"], row["n"]] for row in self.collection.aggregate(self.TOP_VENUES)]

    def top_authors(self, p):
        return [[row["_id"], row["n"]] for row in self.collection.aggregate(self.TOP_AUTHORS)]

    def coauthors(self, p):
        return {row["_id"]: row["n"] for row in self.collection.aggregate(self.coauthor_pipeline(p))}

    # Query definitions (also used for the plans).

    @staticmethod
    def author_filter(p):
        return {"author": p["author"]}

    @staticmethod
    def year_type_query(p):
        return {"type": p["type"], "year": {"$gte": p["from"], "$lte": p["to"]}}

    PER_YEAR = [{"$group": {"_id": "$year", "n": {"$sum": 1}}}]
    TOP_VENUES = [
        {"$project": {"venue": {"$ifNull": ["$journal", "$booktitle"]}}},
        {"$match": {"venue": {"$ne": None}}},
        {"$group": {"_id": "$venue", "n": {"$sum": 1}}},
        {"$sort": {"n": -1, "_id": 1}},
        {"$limit": TOP},
    ]
    # Authors are counted once per publication ($setUnion), as in the view.
    TOP_AUTHORS = [
        {"$project": {"author": {"$setUnion": ["$author", []]}}},
        {"$unwind": "$author"},
        {"$group": {"_id": "$author", "n": {"$sum": 1}}},
        {"$sort": {"n": -1, "_id": 1}},
        {"$limit": TOP},
    ]

    @staticmethod
    def coauthor_pipeline(p):
        # $setUnion: an author listed twice in a publication counts once, as
        # in coauthor_counts().
        return [
            {"$match": {"author": p["author"]}},
            {"$project": {"author": {"$setUnion": ["$author", []]}}},
            {"$unwind": "$author"},
            {"$match": {"author": {"$ne": p["author"]}}},
            {"$group": {"_id": "$author", "n": {"$sum": 1}}},
        ]

    def plan(self, query, variant, parameter):
        """Stages of the winning plan (COLLSCAN, IXSCAN, FETCH, GROUP...)."""
        database = self.collection.database
        if query == "point_read":
            explained = self.collection.find({"_id": parameter["id"]}).explain()
        elif query == "author_search":
            explained = self.collection.find(self.author_filter(parameter)).explain()
        elif query == "year_type_filter":
            explained = self.collection.find(self.year_type_query(parameter)).explain()
        else:
            pipeline = {"per_year": self.PER_YEAR, "top_venues": self.TOP_VENUES,
                        "top_authors": self.TOP_AUTHORS}.get(query) \
                or self.coauthor_pipeline(parameter)
            explained = database.command("aggregate", self.collection.name,
                                         pipeline=pipeline, explain=True)
        stages = []

        def walk(node):
            if isinstance(node, dict):
                if "winningPlan" in node:
                    walk(node["winningPlan"])
                    return
                if isinstance(node.get("stage"), str):
                    stages.append(node["stage"] + (f"({node['indexName']})" if "indexName" in node else ""))
                for key, value in node.items():
                    # Only the winning plan: pymongo's explain() also returns
                    # the candidate plans and their execution.
                    if key not in ("rejectedPlans", "allPlansExecution", "executionStats"):
                        walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(explained)
        return " > ".join(dict.fromkeys(stages)) or "unknown"


# ---------------------------------------------------------------------------
# CouchDB


class CouchDB:
    name = "couchdb"

    def __init__(self, database):
        self.couch = common.CouchDB()
        self.db = self.couch.db_path(database)

    @staticmethod
    def variants(query, indexed):
        if query == "point_read":
            return ["primary"]
        if not indexed:
            return ["noindex"] if query in ("author_search", "year_type_filter", "coauthors") else []
        if query == "year_type_filter":
            return ["mango", "view"]
        return ["view"]

    def run(self, query, variant, parameter):
        return getattr(self, f"{query}_{variant}")(parameter)

    # HTTP helpers

    def _get(self, path, **params):
        response = self.couch.request("GET", f"{self.db}/{path}", params=params)
        if response.status_code == 404 and path != "":
            return None
        if response.status_code != 200:
            raise RuntimeError(f"GET {path}: HTTP {response.status_code} {response.text[:300]}")
        return response.json()

    def find(self, selector):
        response = self.couch.request("POST", f"{self.db}/_find", timeout=SCAN_TIMEOUT,
                                      json={"selector": selector, "limit": MANGO_LIMIT})
        if response.status_code != 200:
            raise RuntimeError(f"_find: HTTP {response.status_code} {response.text[:300]}")
        return response.json()["docs"]

    def view(self, name, **params):
        encoded = {key: json.dumps(value) if key in ("key", "startkey", "endkey") else value
                   for key, value in params.items()}
        return self._get(f"_design/{name}/_view/{name}", **encoded)["rows"]

    def grouped(self, name):
        """(key, count) of every group of a view with _count, page by page:
        memory stays bounded however many groups there are."""
        start = None
        while True:
            params = {"group": "true", "limit": VIEW_PAGE}
            if start is not None:
                params.update(startkey=start, skip=1)
            rows = self.view(name, **params)
            for row in rows:
                yield row["key"], row["value"]
            if len(rows) < VIEW_PAGE:
                return
            start = rows[-1]["key"]

    # Selectors (also used for the plans)

    @staticmethod
    def author_selector(p):
        return {"author": {"$elemMatch": {"$eq": p["author"]}}}

    @staticmethod
    def year_type_selector(p):
        return {"type": p["type"], "year": {"$gte": p["from"], "$lte": p["to"]}}

    # Queries

    def point_read_primary(self, p):
        document = self._get(self.couch.db_path(p["id"]))
        return [document] if document else []

    def author_search_noindex(self, p):
        return self.find(self.author_selector(p))

    def author_search_view(self, p):
        return [row["doc"] for row in self.view("by_author", key=p["author"],
                                                 reduce="false", include_docs="true")]

    def year_type_filter_noindex(self, p):
        return self.find(self.year_type_selector(p))

    year_type_filter_mango = year_type_filter_noindex  # same _find, with the JSON index

    def year_type_filter_view(self, p):
        return [row["doc"] for row in self.view("by_type_year", startkey=[p["type"], p["from"]],
                                                 endkey=[p["type"], p["to"]],
                                                 include_docs="true")]

    def per_year_view(self, p):
        return dict(self.grouped("by_year"))

    def top_venues_view(self, p):
        return top(self.grouped("by_venue"))

    def top_authors_view(self, p):
        return top(self.grouped("by_author"))

    def coauthors_noindex(self, p):
        return coauthor_counts(self.author_search_noindex(p), p["author"])

    def coauthors_view(self, p):
        return coauthor_counts(self.author_search_view(p), p["author"])

    def plan(self, query, variant, parameter):
        if variant == "primary":
            return "GET /{db}/{id} (primary index)"
        if variant == "view":
            return "view"
        selector = (self.author_selector if query in ("author_search", "coauthors")
                    else self.year_type_selector)(parameter)
        response = self.couch.request("POST", f"{self.db}/_explain",
                                      json={"selector": selector, "limit": MANGO_LIMIT})
        index = response.json().get("index", {})
        return f"mango index {index.get('name')} ({index.get('type')})"


# ---------------------------------------------------------------------------
# PostgreSQL


class Postgres:
    """The 7 queries in SQL over the hybrid table: the jsonb document plus the
    columns the queries filter on (id, type, year, venue)."""
    name = "postgres"

    DOC_QUERIES = ("point_read", "author_search", "year_type_filter")
    STATEMENTS = {
        "point_read": ("SELECT doc FROM {table} WHERE id = %s", ("id",)),
        "author_search": ("SELECT doc FROM {table} "
                          "WHERE doc->'author' @> jsonb_build_array(%s::text)", ("author",)),
        "year_type_filter": ("SELECT doc FROM {table} "
                             "WHERE type = %s AND year BETWEEN %s AND %s",
                             ("type", "from", "to")),
        "per_year": ("SELECT year, count(*) FROM {table} WHERE year IS NOT NULL "
                     "GROUP BY year", ()),
        "top_venues": ("SELECT venue, count(*) FROM {table} WHERE venue IS NOT NULL "
                       "GROUP BY venue ORDER BY count(*) DESC, venue COLLATE \"C\" ASC LIMIT 20",
                       ()),
        # DISTINCT: an author listed twice in one publication counts once, like
        # the expected results and the MongoDB and CouchDB definitions.
        "top_authors": ("SELECT a, count(*) FROM (SELECT DISTINCT p.id, a FROM {table} p, "
                        "jsonb_array_elements_text(p.doc->'author') AS a) s "
                        "GROUP BY a ORDER BY count(*) DESC, a COLLATE \"C\" ASC LIMIT 20", ()),
        # DISTINCT: an author listed twice in one publication counts once.
        "coauthors": ("SELECT a, count(*) FROM (SELECT DISTINCT p.id, a FROM {table} p, "
                      "jsonb_array_elements_text(p.doc->'author') AS a "
                      "WHERE p.doc->'author' @> jsonb_build_array(%s::text) AND a <> %s) s "
                      "GROUP BY a", ("author", "author")),
    }

    def __init__(self, database, table="publications"):
        import psycopg
        user, password = common.credentials("POSTGRES_USER", "POSTGRES_PASSWORD")
        host, _, port = os.environ.get("POSTGRES_HOST", "postgres:5432").partition(":")
        self.conn = psycopg.connect(host=host, port=int(port or 5432), user=user,
                                    password=password, dbname=database, autocommit=True)
        self.table = table

    @staticmethod
    def variants(query, indexed):
        if query == "point_read":
            return ["primary"]
        return ["index" if indexed else "noindex"]

    def statement(self, query, parameter):
        sql, keys = self.STATEMENTS[query]
        return sql.format(table=self.table), tuple(parameter[key] for key in keys)

    def rows(self, sql, parameters=()):
        with self.conn.cursor() as cursor:
            cursor.execute(sql, parameters)
            return cursor.fetchall()

    def run(self, query, variant, parameter):
        rows = self.rows(*self.statement(query, parameter))
        if query in self.DOC_QUERIES:
            return [row[0] for row in rows]
        if query in ("per_year", "coauthors"):
            return dict(rows)
        return [list(row) for row in rows]

    def plan(self, query, variant, parameter):
        sql, parameters = self.statement(query, parameter)
        return self.rows(f"EXPLAIN (FORMAT JSON) {sql}", parameters)[0][0]


def target(database, name):
    if database == "postgres":
        return Postgres(name)
    return MongoDB(name) if database == "mongodb" else CouchDB(name)
