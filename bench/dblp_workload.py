"""Part B in the benchmark client: the DBLP workloads on one database.

    python -m bench.dblp_workload --database mongodb --target dblp
        --params results/<run>/params.json --run-dir results/<run> [options]

Steps (--steps; prepare,noindex,build,index by default):

  prepare  remove the documents a stopped run may have left, drop the
           secondary indexes, check that the database holds the documents
           the parameters were computed from, compact, measure the disk
  noindex  queries without secondary index, then writes
  build    build each index, timed separately (bench/dblp_indexes.py), then
           compact and measure the disk again
  index    queries with the indexes, then writes (and, in CouchDB, the time
           to bring the indexes up to date after each write)
  cold     one cold series: --series QUERY/VARIANT run once over its
           parameters, right after the runner restarted the database
           (--list-series prints the series of the index state)

Before any measurement of a step, every query of the step is run once with
each of its parameters and its result compared with the expected one
(count and digest, bench/dblp_params.py): the step stops on any difference.
This round is also the first warm-up; --warmup adds more, per query.

Then each (query, variant) runs --repetitions times over all its parameters,
each execution timed on the client (time.perf_counter, monotonic) from the
request to the complete result in Python. Queries that scan the whole
database (noindex variants) use --scan-params parameters and
--scan-repetitions repetitions: a scan of CouchDB takes minutes.

Writes: --write-batch documents (copies of documents drawn from the data,
with new ids) are inserted, updated (title) and deleted in one batch each,
--repetitions times; the database ends as it started. MongoDB: insert_many,
bulk_write of $set, delete_many, acknowledged with {w: 1, j: true}. CouchDB:
_bulk_docs; an update or delete first reads the revisions (2 requests), as
CouchDB requires them.

Disk usage is measured after an explicit compaction of the data and of the
indexes (--no-compact skips it), since the size of the files depends on
their history otherwise.

Results: rows of <run>/results.csv; query plans in <run>/plans-<database>.json.
"""

import argparse
import copy
import json
import time
from pathlib import Path

from bench import dblp_indexes as indexes
from bench.dblp_queries import QUERIES, signature, target as make_target
from bench.output import ResultWriter
from dblp import common

STEPS = ("prepare", "noindex", "build", "index", "cold")
DEFAULT_STEPS = "prepare,noindex,build,index"  # cold series are driven by the runner
WRITE_PREFIX = "bench-write/"
UPDATED = " [updated]"


class Mismatch(Exception):
    pass


class Workload:

    def __init__(self, args):
        self.args = args
        self.target = make_target(args.database, args.target)
        with open(args.params, encoding="utf-8") as f:
            self.params = json.load(f)
        self.results = ResultWriter(args.run_dir, part="dblp", database=args.database)
        self.queries = args.queries.split(",") if args.queries else list(QUERIES)
        self.plans_path = Path(args.run_dir) / f"plans-{args.database}.json"
        self.plans = json.loads(self.plans_path.read_text(encoding="utf-8")) if self.plans_path.exists() else {}

    # -- measurement plan ----------------------------------------------------

    def plan(self, indexed):
        """[(query, variant, parameters, repetitions)] of a step."""
        items = []
        for query in self.queries:
            if query == "point_read" and indexed:
                continue  # uses the primary index: measured once, without secondary indexes
            for variant in self.target.variants(query, indexed):
                parameters = self.params[query]
                repetitions = self.args.repetitions
                if variant == "noindex":
                    parameters = parameters[:self.args.scan_params]
                    repetitions = self.args.scan_repetitions
                items.append((query, variant, parameters, repetitions))
        return items

    def execute(self, query, variant, parameter):
        started = time.perf_counter()
        result = self.target.run(query, variant, parameter)
        elapsed = time.perf_counter() - started
        found = signature(query, result)
        if found != parameter["expected"]:
            shown = {k: v for k, v in parameter.items() if k not in ("expected", "top")}
            raise Mismatch(f"{self.target.name} {query}/{variant} {shown}: "
                           f"expected {parameter['expected']['count']} results, got {found['count']}"
                           + ("" if found["count"] != parameter["expected"]["count"]
                              else " (same count, different results)"))
        return elapsed, found["count"]

    def check(self, step, items):
        """Runs every query of the step once and compares its results."""
        common.log(f"{step}: checking the results of {len(items)} (query, variant) "
                   "against the expected ones (also the first warm-up)...")
        total, done = sum(len(parameters) for _, _, parameters, _ in items), 0
        for query, variant, parameters, _ in items:
            for parameter in parameters:
                self.execute(query, variant, parameter)
                done += 1
                common.progress(f"{step}/check", done, total)
            self.plans.setdefault(step, {})[f"{query}/{variant}"] = \
                self.target.plan(query, variant, parameters[0])
        self.plans_path.write_text(json.dumps(self.plans, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        common.log(f"{step}: every result matches")

    def measure(self, step, items):
        for query, variant, parameters, repetitions in items:
            item = f"{step}/{query}/{variant}"
            total, done = (self.args.warmup - 1 + repetitions) * len(parameters), 0
            for _ in range(self.args.warmup - 1):
                for parameter in parameters:
                    self.execute(query, variant, parameter)
                    done += 1
                    common.progress(item, done, total)
            started = time.perf_counter()
            for repetition in range(1, repetitions + 1):
                for sample, parameter in enumerate(parameters):
                    elapsed, count = self.execute(query, variant, parameter)
                    done += 1
                    common.progress(item, done, total)
                    for metric, value, unit in (("latency_ms", elapsed * 1000, "ms"),
                                                ("results", count, "count")):
                        self.results.write(workload=query, variant=variant, phase="query",
                                           cache="warm", repetition=repetition, sample=sample,
                                           metric=metric, value=value, unit=unit)
            common.log(f"{step}: {query}/{variant}: {repetitions} x {len(parameters)} "
                       f"executions in {time.perf_counter() - started:,.1f} s")

    def series(self):
        """The (query, variant) of the index state, for the cold series."""
        series = [{"query": "point_read", "variant": "primary"}] if "point_read" in self.queries else []
        return series + [{"query": q, "variant": v} for q, v, _, _ in self.plan(indexed=True)]

    def cold(self):
        """One cold series: each parameter once, right after a restart."""
        query, variant = self.args.series.split("/")
        parameters = self.params[query]
        if variant == "noindex":
            parameters = parameters[:self.args.scan_params]
        started = time.perf_counter()
        for sample, parameter in enumerate(parameters):
            elapsed, count = self.execute(query, variant, parameter)
            common.progress(f"cold/{query}/{variant}", sample + 1, len(parameters))
            for metric, value, unit in (("latency_ms", elapsed * 1000, "ms"),
                                        ("results", count, "count")):
                self.results.write(workload=query, variant=variant, phase="query", cache="cold",
                                   repetition=self.args.repetition, sample=sample,
                                   metric=metric, value=value, unit=unit)
        common.log(f"cold [{self.args.repetition}]: {query}/{variant}: {len(parameters)} "
                   f"executions in {time.perf_counter() - started:,.1f} s")

    def disk(self, state):
        """Compacts (unless --no-compact) and records the size of the data and
        of each index."""
        if not self.args.no_compact:
            seconds = indexes.compact(self.target, item=f"{state}/compaction")
            self.results.write(workload="all", variant=state, phase="compaction", repetition=1,
                               metric="duration_s", value=seconds, unit="s")
            common.log(f"{state}: compaction in {seconds:,.1f} s")
        for name, implementation, file_bytes, logical_bytes in indexes.sizes(self.target):
            for metric, value in (("file_bytes", file_bytes), ("logical_bytes", logical_bytes)):
                if value is not None:
                    self.results.write(workload=name, variant=state, phase="disk",
                                       operation=implementation, repetition=1,
                                       metric=metric, value=value, unit="bytes")
            common.log(f"{state}: disk: {name} ({implementation}): {file_bytes / 1e6:,.1f} MB")

    # -- steps ---------------------------------------------------------------

    def prepare(self):
        removed = remove_leftovers(self.target)
        if removed:
            common.log(f"prepare: removed {removed} documents left by a stopped run")
        indexes.drop(self.target)
        left = indexes.secondary_indexes(self.target)
        if left:
            common.die(f"prepare: secondary indexes left after the drop: {left}")
        count = document_count(self.target)
        if count != self.params["total"]:
            common.die(f"prepare: the database holds {count:,} documents, the parameters were "
                       f"computed from {self.params['total']:,} ({self.params['jsonl']})")
        common.log(f"prepare: {count:,} documents, no secondary index")
        self.disk("noindex")

    def queries_and_writes(self, step, indexed):
        if indexes.secondary_indexes(self.target) and not indexed:
            common.die(f"{step}: secondary indexes exist, run the prepare step first")
        items = self.plan(indexed)
        self.check(step, items)
        self.measure(step, items)
        if self.args.write_repetitions:
            self.writes(step, indexed)

    def build(self):
        starting = lambda name, implementation: common.progress(
            f"build/{name}/{implementation}", 0, 1)
        for name, implementation, seconds, size in indexes.build(self.target, starting):
            common.progress(f"build/{name}/{implementation}", 1, 1)
            variant = implementation if self.target.name == "couchdb" else "index"
            for metric, value, unit in (("duration_s", seconds, "s"), ("size_bytes", size, "bytes")):
                self.results.write(workload=name, variant=variant, phase="index_build",
                                   operation=implementation, repetition=1,
                                   metric=metric, value=value, unit=unit)
            common.log(f"build: {name} ({implementation}): {seconds:,.1f} s, {size / 1e6:,.1f} MB")
        self.disk("index")

    def writes(self, step, indexed):
        templates = self.params["write_templates"]
        run = Path(self.args.run_dir).name
        for repetition in range(1, self.args.write_repetitions + 1):
            common.progress(f"{step}/writes", repetition - 1, self.args.write_repetitions)
            documents = [{**copy.deepcopy(doc), "_id": f"{WRITE_PREFIX}{run}/{step}/{repetition:02d}/{i:04d}"}
                         for i, doc in enumerate(templates)]
            for operation, seconds in write_batch(self.target, documents,
                                                   refresh=indexed and self.target.name == "couchdb"):
                phase = "index_refresh" if operation.endswith("+refresh") else "write"
                self.results.write(workload="writes", variant=step, phase=phase,
                                   operation=operation.replace("+refresh", ""),
                                   repetition=repetition, metric="latency_ms",
                                   value=seconds * 1000, unit="ms")
        common.progress(f"{step}/writes", self.args.write_repetitions, self.args.write_repetitions)
        common.log(f"{step}: writes: {self.args.write_repetitions} x (insert, update, delete) "
                   f"of {len(templates)} documents")

    def run(self):
        for step in self.args.steps.split(","):
            if step == "prepare":
                self.prepare()
            elif step == "noindex":
                self.queries_and_writes("noindex", indexed=False)
            elif step == "build":
                self.build()
            elif step == "index":
                self.queries_and_writes("index", indexed=True)
            elif step == "cold":
                self.cold()
            else:
                common.die(f"unknown step {step} (expected {', '.join(STEPS)})")


# -- helpers on both databases ------------------------------------------------


def document_count(target):
    if target.name == "postgres":
        return target.conn.execute(f"SELECT count(*) FROM {target.table}").fetchone()[0]
    if target.name == "mongodb":
        return target.collection.count_documents({})
    info = target._get("")
    return info["doc_count"] - len(indexes.couch_design_documents(target))


def remove_leftovers(target):
    if target.name == "postgres":
        return target.conn.execute(f"DELETE FROM {target.table} WHERE id LIKE %s",
                                   (f"{WRITE_PREFIX}%",)).rowcount
    if target.name == "mongodb":
        return target.collection.delete_many({"_id": {"$regex": f"^{WRITE_PREFIX}"}}).deleted_count
    rows = target._get("_all_docs", startkey=json.dumps(WRITE_PREFIX),
                       endkey=json.dumps(WRITE_PREFIX + "￰"))["rows"]
    if rows:
        couch_bulk(target, [{"_id": r["id"], "_rev": r["value"]["rev"], "_deleted": True} for r in rows])
    return len(rows)


def couch_bulk(target, documents):
    response = target.couch.request("POST", f"{target.db}/_bulk_docs", json={"docs": documents})
    if response.status_code not in (201, 202):
        raise RuntimeError(f"_bulk_docs: HTTP {response.status_code} {response.text[:300]}")
    failed = [r for r in response.json() if "error" in r]
    if failed:
        raise RuntimeError(f"_bulk_docs: {len(failed)} documents failed, e.g. {failed[0]}")


def couch_revisions(target, ids, include_docs):
    response = target.couch.request("POST", f"{target.db}/_all_docs",
                                    params={"include_docs": "true"} if include_docs else {},
                                    json={"keys": ids})
    if response.status_code != 200:
        raise RuntimeError(f"_all_docs: HTTP {response.status_code}")
    return response.json()["rows"]


def write_batch(target, documents, refresh=False):
    """Inserts, updates and deletes the documents; yields (operation, seconds),
    and ("<operation>+refresh", seconds) for the index refresh of CouchDB."""
    ids = [d["_id"] for d in documents]
    if target.name == "postgres":
        from psycopg.types.json import Jsonb
        rows = [(d["_id"], d.get("type"), d.get("year"),
                 d.get("journal") or d.get("booktitle"), Jsonb(d)) for d in documents]
        started = time.perf_counter()
        with target.conn.cursor() as cursor:
            cursor.executemany(f"INSERT INTO {target.table} (id, type, year, venue, doc) "
                               "VALUES (%s, %s, %s, %s, %s)", rows)
        yield "insert", time.perf_counter() - started
        started = time.perf_counter()
        with target.conn.cursor() as cursor:
            cursor.execute(f"UPDATE {target.table} SET doc = doc || jsonb_build_object("
                           "'title', coalesce(doc->>'title', '') || %s) WHERE id = ANY(%s)",
                           (UPDATED, ids))
            matched = cursor.rowcount
        yield "update", time.perf_counter() - started
        started = time.perf_counter()
        with target.conn.cursor() as cursor:
            cursor.execute(f"DELETE FROM {target.table} WHERE id = ANY(%s)", (ids,))
            deleted = cursor.rowcount
        yield "delete", time.perf_counter() - started
        if not (len(rows) == matched == deleted == len(documents)):
            raise RuntimeError(f"writes: {len(rows)} inserted, {matched} updated, {deleted} deleted")
        return
    if target.name == "mongodb":
        from pymongo import UpdateOne
        updates = [UpdateOne({"_id": d["_id"]}, {"$set": {"title": d.get("title", "") + UPDATED}})
                   for d in documents]
        started = time.perf_counter()
        inserted = target.collection.insert_many(documents, ordered=True).inserted_ids
        yield "insert", time.perf_counter() - started
        started = time.perf_counter()
        matched = target.collection.bulk_write(updates, ordered=True).matched_count
        yield "update", time.perf_counter() - started
        started = time.perf_counter()
        deleted = target.collection.delete_many({"_id": {"$in": ids}}).deleted_count
        yield "delete", time.perf_counter() - started
        if not len(inserted) == matched == deleted == len(documents):
            raise RuntimeError(f"writes: {len(inserted)} inserted, {matched} updated, {deleted} deleted")
        return

    def refreshed(operation):
        if refresh:
            started = time.perf_counter()
            indexes.couch_refresh(target)
            yield f"{operation}+refresh", time.perf_counter() - started

    started = time.perf_counter()
    couch_bulk(target, documents)
    yield "insert", time.perf_counter() - started
    yield from refreshed("insert")

    started = time.perf_counter()
    current = [row["doc"] for row in couch_revisions(target, ids, include_docs=True)]
    for document in current:
        document["title"] = document.get("title", "") + UPDATED
    couch_bulk(target, current)
    yield "update", time.perf_counter() - started
    yield from refreshed("update")

    started = time.perf_counter()
    rows = couch_revisions(target, ids, include_docs=False)
    couch_bulk(target, [{"_id": r["id"], "_rev": r["value"]["rev"], "_deleted": True} for r in rows])
    yield "delete", time.perf_counter() - started
    yield from refreshed("delete")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database", choices=("mongodb", "couchdb", "postgres"), required=True)
    parser.add_argument("--target", default="dblp", help="database name (default: dblp)")
    parser.add_argument("--params", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--steps", default=DEFAULT_STEPS, help=f"among {','.join(STEPS)}")
    parser.add_argument("--queries", help=f"subset of {','.join(QUERIES)}")
    parser.add_argument("--repetitions", type=int, default=10)
    parser.add_argument("--warmup", type=int, default=1, help="warm-up rounds (at least 1: the check)")
    parser.add_argument("--scan-params", type=int, default=3)
    parser.add_argument("--scan-repetitions", type=int, default=3)
    parser.add_argument("--write-repetitions", type=int, default=10, help="0: no writes")
    parser.add_argument("--no-compact", action="store_true",
                        help="measure the disk without compacting first")
    parser.add_argument("--series", help="cold step: QUERY/VARIANT")
    parser.add_argument("--repetition", type=int, default=1, help="cold step: repetition number")
    parser.add_argument("--list-series", action="store_true",
                        help="print the (query, variant) of the cold series as JSON and stop")
    args = parser.parse_args(argv)
    args.warmup = max(1, args.warmup)
    if "cold" in args.steps.split(",") and not args.series and not args.list_series:
        parser.error("the cold step needs --series QUERY/VARIANT")
    try:
        workload = Workload(args)
        if args.list_series:
            print(json.dumps(workload.series()))
            return
        workload.run()
    except Mismatch as e:
        common.die(f"results differ from the expected ones, nothing more is measured: {e}")


if __name__ == "__main__":
    main()
