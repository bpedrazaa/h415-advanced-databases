"""Loads the DBLP JSON Lines file into MongoDB with mongoimport.

    python3 dblp/load_mongodb.py [--jsonl FILE] [--database dblp]
                                 [--collection publications]
                                 [--workers 1] [--batch-size 1000] [--drop]

mongoimport runs in a throwaway container of the MongoDB image (docker run
--rm), on the Docker network of the stack, with the directory of the JSON
Lines file mounted read-only; in the benchmark client (MONGO_TOOLS=local),
it runs directly. Writes are acknowledged with {w: 1, j: true},
as in part A (journal=true): each batch is in the on-disk journal before it
is acknowledged. The measured time includes the start of the container
(about a second).

Credentials: MONGO_INITDB_ROOT_USERNAME and MONGO_INITDB_ROOT_PASSWORD
(see dblp/common.py). Results: results/dblp/<date>_load-mongodb/
(meta.txt, load.json, mongoimport.log).
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import common

WRITE_CONCERN = "{w: 1, j: true}"
PERCENT = re.compile(r"\((\d+(?:\.\d+)?)%\)")
IMPORTED = re.compile(r"(\d+) document\(s\) imported successfully\. "
                      r"(\d+) document\(s\) failed to import\.")


def collection_state(database, collection):
    """Server version, and whether the collection exists and how many documents it holds."""
    return common.mongosh_json(f"""
        const d = db.getSiblingDB({json.dumps(database)});
        const exists = d.getCollectionNames().includes({json.dumps(collection)});
        print(EJSON.stringify({{
            version: db.version(),
            exists: exists,
            count: exists ? d.getCollection({json.dumps(collection)}).countDocuments({{}}) : 0
        }}));
    """)


def collection_stats(database, collection):
    return common.mongosh_json(f"""
        const c = db.getSiblingDB({json.dumps(database)}).getCollection({json.dumps(collection)});
        const s = c.aggregate([{{$collStats: {{storageStats: {{}}}}}}]).toArray()[0].storageStats;
        print(EJSON.stringify({{
            count: c.countDocuments({{}}),
            size: s.size, storageSize: s.storageSize,
            totalIndexSize: s.totalIndexSize, nindexes: s.nindexes
        }}));
    """)


def mongoimport_version():
    command = ["mongoimport", "--version"]
    if not common.local_mongo_tools():
        command = ["docker", "run", "--rm", "--network", "none", common.mongo_image(), *command]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return result.stdout.splitlines()[0].split()[-1] if result.returncode == 0 else "unknown"


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jsonl", type=Path,
                        help=f"JSON Lines file (default: $DBLP_DIR/{common.JSONL_NAME})")
    parser.add_argument("--database", default="dblp", help="MongoDB database (default: dblp)")
    parser.add_argument("--collection", default="publications",
                        help="collection (default: publications)")
    parser.add_argument("--workers", type=int, default=1,
                        help="mongoimport --numInsertionWorkers (default: 1)")
    parser.add_argument("--batch-size", type=int, default=1000,
                        help="mongoimport --batchSize, documents per insert (default: 1000)")
    parser.add_argument("--output", type=Path,
                        help="results directory (default: results/dblp/<date>_load-mongodb)")
    parser.add_argument("--drop", action="store_true",
                        help="drop the collection first if it already holds documents")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    jsonl = (args.jsonl or common.dblp_dir() / common.JSONL_NAME).resolve()
    manifest = common.load_manifest(jsonl)
    common.check_docker_network()

    state = collection_state(args.database, args.collection)
    if state["count"] and not args.drop:
        common.die(f"{args.database}.{args.collection} already holds {state['count']:,} "
                   "documents; use --drop to drop the collection first")

    output = common.new_results_dir("load-mongodb", args.output)
    common.write_meta(output / "meta.txt", {
        "date": common.now_iso(),
        "part": "dblp",
        "phase": "load",
        "database": "mongodb",
        "target": f"{args.database}.{args.collection}",
        "jsonl": jsonl.name,
        "jsonl_sha256": manifest["output"]["sha256"],
        "documents": manifest["total"],
        "batch_size": args.batch_size,
        "workers": args.workers,
        "write_concern": WRITE_CONCERN,
        "mongodb_version": state["version"],
        "mongoimport_version": mongoimport_version(),
        "mongo_tools": common.mongo_tools_origin(),
        **common.common_meta(),
    })

    mongoimport_args = [
        "--db", args.database, "--collection", args.collection,
        "--file", f"{common.tool_dir(jsonl.parent, '/dblp')}/{jsonl.name}", "--type", "json",
        "--numInsertionWorkers", str(args.workers), "--batchSize", str(args.batch_size),
        "--writeConcern", WRITE_CONCERN,
    ] + (["--drop"] if args.drop else [])
    command = common.mongo_tool_command("mongoimport", mongoimport_args,
                                        mounts=[(jsonl.parent, "/dblp")])

    common.log(f"Loading {manifest['total']:,} documents into MongoDB "
               f"{args.database}.{args.collection} (batches of {args.batch_size}, "
               f"{args.workers} worker(s), write concern {WRITE_CONCERN})")
    started = time.monotonic()
    imported = failed = None
    with open(output / "mongoimport.log", "w", encoding="utf-8") as log_file, \
            subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace") as process:
        for line in process.stdout:
            log_file.write(line)
            sys.stderr.write(line)
            percent = PERCENT.search(line)  # mongoimport: [###...] db.coll 1.2GB/3.6GB (33.3%)
            if percent:
                common.progress("load/mongodb", float(percent.group(1)), 100)
            match = IMPORTED.search(line)
            if match:
                imported, failed = int(match.group(1)), int(match.group(2))
    elapsed = time.monotonic() - started

    if process.returncode != 0 or imported is None:
        common.die(f"mongoimport failed (exit code {process.returncode}), "
                   f"see {output / 'mongoimport.log'}")

    stats = collection_stats(args.database, args.collection)
    result = {
        "database": "mongodb",
        "target": f"{args.database}.{args.collection}",
        "documents_expected": manifest["total"],
        "documents_written": imported,
        "documents_failed": failed,
        "elapsed_s": round(elapsed, 2),
        "documents_per_s": round(imported / elapsed) if elapsed else None,
        "batch_size": args.batch_size,
        "workers": args.workers,
        "write_concern": WRITE_CONCERN,
        "count": stats["count"],
        "sizes_bytes": {key: stats[key] for key in ("size", "storageSize", "totalIndexSize")},
        "indexes": stats["nindexes"],
    }
    common.write_json(output / "load.json", result)

    common.log(f"{imported:,} documents written in {elapsed:,.1f} s "
               f"({result['documents_per_s']:,}/s)")
    problems = []
    if failed:
        problems.append(f"{failed:,} documents failed to import, see {output / 'mongoimport.log'}")
    if imported != manifest["total"]:
        problems.append(f"{imported:,} documents imported, the manifest announces {manifest['total']:,}")
    if stats["count"] != imported:
        problems.append(f"the collection holds {stats['count']:,} documents, {imported:,} were imported")
    if problems:
        common.die("; ".join(problems))
    common.log(f"Results: {output}")


if __name__ == "__main__":
    main()
