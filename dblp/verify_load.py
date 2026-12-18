"""Checks that the DBLP documents were loaded completely and identically.

    python3 dblp/verify_load.py [--jsonl FILE] [--databases "mongodb couchdb postgres"]
                                [--mongo-database dblp] [--collection publications]
                                [--couchdb-database dblp] [--postgres-database dblp]
                                [--postgres-table publications]
                                [--sample-size 1000] [--seed 415]

1. Counts: the total and the number of documents of each type, in the
   selected databases, must equal the manifest of the JSON Lines file; year
   must be an integer (or absent) in the selected databases.
2. Content: --sample-size keys are drawn from the JSON Lines file with a
   fixed seed; each document must be identical, field by field, in the file
   and in the selected databases (the CouchDB revision _rev excepted).

MongoDB counts are computed by the server (aggregation). CouchDB has no
index to count by type yet, so every document is read through _all_docs,
which takes a few minutes on the complete file. PostgreSQL counts and sample
use the hybrid `publications` table.

Results: results/dblp/<date>_verify/ (meta.txt, verify.json). The exit
status is 1 if anything differs.
"""

import argparse
import json
import random
import time
from collections import Counter
from pathlib import Path

import common
import load_postgres

DEFAULT_SEED = 415
PAGE_SIZE = 10_000
PROGRESS_EVERY = 1_000_000


def canonical(value):
    """JSON text independent of key order, which keeps the value types
    apart (2023 and 2023.0 differ)."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def year_type(document):
    if "year" not in document:
        return "absent"
    year = document["year"]
    return "integer" if type(year) is int else type(year).__name__


def differing_fields(expected, actual):
    """Names of the fields that differ between two documents (missing,
    extra, or with another value or type)."""
    return sorted(field for field in set(expected) | set(actual)
                  if field not in expected or field not in actual
                  or canonical(expected[field]) != canonical(actual[field]))


def sample_documents(jsonl, total, size, seed):
    """Documents at `size` line numbers drawn from range(total) with `seed`,
    keyed by _id, in file order."""
    chosen = set(random.Random(seed).sample(range(total), min(size, total)))
    documents = {}
    with open(jsonl, "rb") as f:
        for number, line in enumerate(f):
            if number in chosen:
                document = json.loads(line)
                documents[document["_id"]] = document
                if len(documents) == len(chosen):
                    break
    return documents


def mongodb_counts(database, collection):
    rows = common.mongosh_json(f"""
        const c = db.getSiblingDB({json.dumps(database)}).getCollection({json.dumps(collection)});
        print(EJSON.stringify(c.aggregate([
            {{$group: {{_id: {{type: "$type", year: {{$type: "$year"}}}}, n: {{$sum: 1}}}}}}
        ]).toArray()));
    """)
    by_type, year_types = Counter(), Counter()
    names = {"int": "integer", "missing": "absent"}
    for row in rows:
        by_type[row["_id"]["type"]] += row["n"]
        year_types[names.get(row["_id"]["year"], row["_id"]["year"])] += row["n"]
    return by_type, year_types


def couchdb_counts(couch, database):
    """Reads every document of the database, page by page."""
    by_type, year_types = Counter(), Counter()
    path = f"{couch.db_path(database)}/_all_docs"
    last, total, next_progress = None, 0, PROGRESS_EVERY
    started = time.monotonic()
    while True:
        params = {"include_docs": "true", "limit": PAGE_SIZE}
        if last is not None:
            params.update(startkey=json.dumps(last), skip=1)
        response = couch.request("GET", path, params=params)
        if response.status_code != 200:
            common.die(f"CouchDB _all_docs: HTTP {response.status_code} {response.text[:300]}")
        rows = response.json()["rows"]
        if not rows:
            break
        for row in rows:
            if row["id"].startswith("_design/"):
                continue
            by_type[row["doc"].get("type")] += 1
            year_types[year_type(row["doc"])] += 1
        total += len(rows)
        last = rows[-1]["id"]
        if total >= next_progress:
            common.log(f"CouchDB: {total:,} documents read "
                       f"({total / (time.monotonic() - started):,.0f}/s)")
            next_progress += PROGRESS_EVERY
    return by_type, year_types


def couchdb_documents(couch, database, keys):
    response = couch.request("POST", f"{couch.db_path(database)}/_all_docs",
                             params={"include_docs": "true"}, json={"keys": keys})
    if response.status_code != 200:
        common.die(f"CouchDB _all_docs: HTTP {response.status_code} {response.text[:300]}")
    documents = {}
    for row in response.json()["rows"]:
        if row.get("doc"):
            document = dict(row["doc"])
            document.pop("_rev", None)
            documents[row["id"]] = document
    return documents


def postgres_counts(database, table):
    with load_postgres.connection(database) as connection:
        type_rows = connection.execute(
            f"SELECT type, count(*) FROM {table} GROUP BY type").fetchall()
        absent, present = connection.execute(
            f"SELECT count(*) FILTER (WHERE year IS NULL), "
            f"count(*) FILTER (WHERE year IS NOT NULL) FROM {table}").fetchone()
    return Counter({kind: n for kind, n in type_rows}), Counter(
        {"absent": absent, "integer": present})


def postgres_documents(database, table, keys):
    with load_postgres.connection(database) as connection:
        rows = connection.execute(
            f"SELECT id, doc FROM {table} WHERE id = ANY(%s)", (keys,)).fetchall()
    return {row[0]: row[1] for row in rows}


def compare_counts(manifest, counts):
    """Rows of the count table, and whether every database matches."""
    expected = {
        **{f"type: {t}": n for t, n in manifest["counts"].items()},
        "total": manifest["total"],
        "year: integer": manifest["total"] - manifest["documents_without_year"],
        "year: absent": manifest["documents_without_year"],
    }
    actual = {}
    for db, (by_type, year_types) in counts.items():
        actual[db] = {
            **{f"type: {t}": n for t, n in by_type.items()},
            "total": sum(by_type.values()),
            **{f"year: {t}": n for t, n in year_types.items()},
        }
    rows, ok = [], True
    for name in list(expected) + sorted({k for a in actual.values() for k in a} - set(expected)):
        row = {"check": name, "manifest": expected.get(name, 0),
               **{db: values.get(name, 0) for db, values in actual.items()}}
        ok &= all(row[db] == row["manifest"] for db in actual)
        rows.append(row)
    return rows, ok


def compare_samples(source, loaded):
    """Per database: identical, missing and differing documents of the sample."""
    report = {}
    for db, documents in loaded.items():
        missing = [key for key in source if key not in documents]
        different = {key: differing_fields(source[key], documents[key])
                     for key in source if key in documents
                     and canonical(source[key]) != canonical(documents[key])}
        report[db] = {"identical": len(source) - len(missing) - len(different),
                      "missing": missing, "different": different}
    return report


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jsonl", type=Path,
                        help=f"JSON Lines file (default: $DBLP_DIR/{common.JSONL_NAME})")
    parser.add_argument("--databases", default="mongodb couchdb postgres",
                        help="databases to verify (default: mongodb couchdb postgres)")
    parser.add_argument("--mongo-database", default="dblp", help="default: dblp")
    parser.add_argument("--collection", default="publications", help="default: publications")
    parser.add_argument("--couchdb-database", default="dblp", help="default: dblp")
    parser.add_argument("--postgres-database", default="dblp", help="default: dblp")
    parser.add_argument("--postgres-table", default="publications", help="default: publications")
    parser.add_argument("--sample-size", type=int, default=1000, help="default: 1000")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help=f"seed of the sample (default: {DEFAULT_SEED})")
    parser.add_argument("--output", type=Path,
                        help="results directory (default: results/dblp/<date>_verify)")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    jsonl = (args.jsonl or common.dblp_dir() / common.JSONL_NAME).resolve()
    manifest = common.load_manifest(jsonl)
    common.check_docker_network()
    databases = args.databases.split()
    couch = common.CouchDB() if "couchdb" in databases else None
    output = common.new_results_dir("verify", args.output)
    meta = {
        "date": common.now_iso(),
        "part": "dblp",
        "phase": "verify",
        "jsonl": jsonl.name,
        "jsonl_sha256": manifest["output"]["sha256"],
        "documents": manifest["total"],
        "mongodb_target": f"{args.mongo_database}.{args.collection}",
        "couchdb_target": args.couchdb_database,
        "postgres_target": f"{args.postgres_database}.{args.postgres_table}",
        "sample_size": args.sample_size,
        "seed": args.seed,
        **common.common_meta(),
    }
    if couch:
        meta["couchdb_version"] = couch.version()
    common.write_meta(output / "meta.txt", meta)

    counts = {}
    if "mongodb" in databases:
        common.log("Counting the documents in MongoDB...")
        counts["mongodb"] = mongodb_counts(args.mongo_database, args.collection)
    if "couchdb" in databases:
        common.log("Counting the documents in CouchDB (reads every document)...")
        counts["couchdb"] = couchdb_counts(couch, args.couchdb_database)
    if "postgres" in databases:
        common.log("Counting the documents in PostgreSQL...")
        counts["postgres"] = postgres_counts(args.postgres_database, args.postgres_table)
    count_rows, counts_ok = compare_counts(manifest, counts)

    common.log(f"Comparing {args.sample_size} documents drawn with seed {args.seed}...")
    source = sample_documents(jsonl, manifest["total"], args.sample_size, args.seed)
    keys = list(source)
    loaded = {}
    if "mongodb" in databases:
        loaded["mongodb"] = {d["_id"]: d for d in common.mongoexport_documents(
            args.mongo_database, args.collection, {"_id": {"$in": keys}})}
    if "couchdb" in databases:
        loaded["couchdb"] = couchdb_documents(couch, args.couchdb_database, keys)
    if "postgres" in databases:
        loaded["postgres"] = postgres_documents(
            args.postgres_database, args.postgres_table, keys)
    samples = compare_samples(source, loaded)
    samples_ok = all(not r["missing"] and not r["different"] for r in samples.values())

    common.write_json(output / "verify.json", {
        "counts": count_rows, "counts_ok": counts_ok,
        "sample": {"size": len(source), "seed": args.seed, **samples}, "sample_ok": samples_ok,
    })

    labels = {"mongodb": "MongoDB", "couchdb": "CouchDB", "postgres": "PostgreSQL"}
    print(f"\n{'check':<24}{'manifest':>12}" + "".join(
        f"{labels[db]:>12}" for db in counts))
    for row in count_rows:
        mark = "" if all(row[db] == row["manifest"] for db in counts) else "  <- differs"
        print(f"{row['check']:<24}{row['manifest']:>12,}" + "".join(
            f"{row[db]:>12,}" for db in counts) + mark)
    print(f"\nSample of {len(source)} documents (seed {args.seed}), compared with the file:")
    for db, report in samples.items():
        print(f"  {db}: {report['identical']} identical, {len(report['missing'])} missing, "
              f"{len(report['different'])} different")
        for key, fields in list(report["different"].items())[:5]:
            print(f"    {key}: {', '.join(fields)}")
    print()

    if not (counts_ok and samples_ok):
        common.die(f"the databases do not match the file, see {output / 'verify.json'}")
    common.log(f"OK: complete and identical loads. Results: {output}")


if __name__ == "__main__":
    main()
