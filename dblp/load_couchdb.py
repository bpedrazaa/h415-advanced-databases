"""Loads the DBLP JSON Lines file into CouchDB with POST /{db}/_bulk_docs.

    python3 dblp/load_couchdb.py [--jsonl FILE] [--database dblp] [--q 2]
                                 [--batch-size 1000] [--workers 1] [--recreate]

The database is created with n=1 (the single node holds one copy of each
document) and q shards. The lines of the JSON Lines file are sent as they
are, --batch-size documents per request, over keep-alive HTTP sessions (one
per worker). CouchDB syncs each batch to disk before answering.

Every document of every response is checked: failures (conflicts, errors)
are counted, written to failures.jsonl and make the script fail, none is
ignored. CouchDB answers 201, or 202 when the write quorum is not met; both
are accepted, and the codes actually returned are recorded.

Credentials: COUCHDB_USER and COUCHDB_PASSWORD (see dblp/common.py).
Results: results/dblp/<date>_load-couchdb/ (meta.txt, load.json).
"""

import argparse
import json
import time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import common

ACCEPTED_STATUSES = (201, 202)
PROGRESS_EVERY = 500_000


def read_batches(path, size):
    """Yields the lines of a JSON Lines file (bytes, without the newline)
    by lists of at most `size`."""
    batch = []
    with open(path, "rb") as f:
        for line in f:
            line = line.rstrip(b"\n")
            if line:
                batch.append(line)
                if len(batch) == size:
                    yield batch
                    batch = []
    if batch:
        yield batch


def bulk_body(lines):
    """Body of a _bulk_docs request, built from the raw lines: the documents
    are sent exactly as they are in the file (no parsing, no re-encoding)."""
    return b'{"docs":[' + b",".join(lines) + b"]}"


class BulkStats:
    """Accounts for the _bulk_docs responses, document by document."""

    def __init__(self, failures_file):
        self.failures_file = failures_file
        self.statuses = Counter()  # HTTP status -> requests
        self.errors = Counter()    # CouchDB error -> documents
        self.sent = 0
        self.written = 0

    def add(self, status, results, sent):
        self.statuses[status] += 1
        self.sent += sent
        if len(results) != sent:
            raise ValueError(f"_bulk_docs returned {len(results)} results for {sent} documents")
        for result in results:
            if "error" in result:
                self.errors[result["error"]] += 1
                self.failures_file.write(json.dumps(
                    {key: result.get(key) for key in ("id", "error", "reason")}) + "\n")
            elif result.get("ok") and result.get("rev"):
                self.written += 1
            else:
                self.errors["unexpected_result"] += 1
                self.failures_file.write(json.dumps(result) + "\n")

    @property
    def failed(self):
        return sum(self.errors.values())


def post_batch(couch, database, lines):
    response = couch.request("POST", f"{couch.db_path(database)}/_bulk_docs",
                             data=bulk_body(lines),
                             headers={"Content-Type": "application/json"})
    if response.status_code not in ACCEPTED_STATUSES:
        raise RuntimeError(f"_bulk_docs: HTTP {response.status_code} {response.text[:500]}")
    return response.status_code, response.json(), len(lines)


def create_database(couch, database, q, recreate):
    path = couch.db_path(database)
    response = couch.request("GET", path)
    if response.status_code == 200:
        if not recreate:
            common.die(f"CouchDB database '{database}' already exists "
                       f"({response.json().get('doc_count')} documents); "
                       "use --recreate to delete and recreate it")
        common.log(f"Deleting the existing database '{database}' (--recreate)...")
        response = couch.request("DELETE", path)
        if response.status_code not in (200, 202):
            common.die(f"could not delete '{database}': HTTP {response.status_code} {response.text}")

    response = couch.request("PUT", path, params={"q": q, "n": 1})
    if response.status_code not in ACCEPTED_STATUSES:
        common.die(f"could not create '{database}': HTTP {response.status_code} {response.text}")
    cluster = couch.request("GET", path).json()["cluster"]
    if cluster["n"] != 1 or cluster["q"] != q:
        common.die(f"'{database}' was created with {cluster}, expected n=1 and q={q}")
    return cluster


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jsonl", type=Path,
                        help=f"JSON Lines file (default: $DBLP_DIR/{common.JSONL_NAME})")
    parser.add_argument("--database", default="dblp", help="CouchDB database (default: dblp)")
    parser.add_argument("--q", type=int, default=2, help="number of shards (default: 2)")
    parser.add_argument("--batch-size", type=int, default=1000,
                        help="documents per _bulk_docs request (default: 1000)")
    parser.add_argument("--workers", type=int, default=1,
                        help="concurrent requests (default: 1)")
    parser.add_argument("--output", type=Path,
                        help="results directory (default: results/dblp/<date>_load-couchdb)")
    parser.add_argument("--recreate", action="store_true",
                        help="delete and recreate the database if it exists")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    jsonl = (args.jsonl or common.dblp_dir() / common.JSONL_NAME).resolve()
    manifest = common.load_manifest(jsonl)
    couch = common.CouchDB()
    version = couch.version()

    cluster = create_database(couch, args.database, args.q, args.recreate)
    output = common.new_results_dir("load-couchdb", args.output)
    common.write_meta(output / "meta.txt", {
        "date": common.now_iso(),
        "part": "dblp",
        "phase": "load",
        "database": "couchdb",
        "target": args.database,
        "jsonl": jsonl.name,
        "jsonl_sha256": manifest["output"]["sha256"],
        "documents": manifest["total"],
        "batch_size": args.batch_size,
        "workers": args.workers,
        "couchdb_q": cluster["q"],
        "couchdb_n": cluster["n"],
        "write_guarantee": "batch synced to disk before the response (CouchDB 3)",
        "couchdb_version": version,
        **common.common_meta(),
    })

    common.log(f"Loading {manifest['total']:,} documents into CouchDB '{args.database}' "
               f"(q={cluster['q']}, n={cluster['n']}, batches of {args.batch_size}, "
               f"{args.workers} worker(s))")
    started = time.monotonic()
    next_progress = PROGRESS_EVERY
    with open(output / "failures.jsonl", "w", encoding="utf-8") as failures, \
            ThreadPoolExecutor(max_workers=args.workers) as pool:
        stats = BulkStats(failures)
        pending = set()

        def collect(futures):
            nonlocal next_progress
            for future in futures:
                stats.add(*future.result())
            common.progress("load/couchdb", stats.sent, manifest["total"])
            if stats.sent >= next_progress:
                rate = stats.sent / (time.monotonic() - started)
                common.log(f"{stats.sent:,} documents ({rate:,.0f}/s)")
                next_progress += PROGRESS_EVERY

        try:
            for batch in read_batches(jsonl, args.batch_size):
                pending.add(pool.submit(post_batch, couch, args.database, batch))
                # A few batches in flight at most: memory stays constant.
                if len(pending) >= 2 * args.workers:
                    done, pending = wait(pending, return_when=FIRST_COMPLETED)
                    collect(done)
            collect(pending)
        except (RuntimeError, ValueError) as e:
            for future in pending:
                future.cancel()
            common.die(f"loading stopped: {e}")
    elapsed = time.monotonic() - started

    info = couch.request("GET", couch.db_path(args.database)).json()
    result = {
        "database": "couchdb",
        "target": args.database,
        "documents_expected": manifest["total"],
        "documents_sent": stats.sent,
        "documents_written": stats.written,
        "documents_failed": dict(stats.errors),
        "http_statuses": {str(code): n for code, n in sorted(stats.statuses.items())},
        "elapsed_s": round(elapsed, 2),
        "documents_per_s": round(stats.written / elapsed) if elapsed else None,
        "batch_size": args.batch_size,
        "workers": args.workers,
        "cluster": info.get("cluster"),
        "doc_count": info.get("doc_count"),
        "doc_del_count": info.get("doc_del_count"),
        "sizes_bytes": info.get("sizes"),
    }
    common.write_json(output / "load.json", result)
    if not stats.failed:
        (output / "failures.jsonl").unlink()

    statuses = ", ".join(f"HTTP {code}: {n:,} requests" for code, n in result["http_statuses"].items())
    common.log(f"{stats.written:,} documents written in {elapsed:,.1f} s "
               f"({result['documents_per_s']:,}/s); {statuses}")
    problems = []
    if stats.failed:
        problems.append(f"{stats.failed:,} documents failed {dict(stats.errors)}, "
                        f"see {output / 'failures.jsonl'}")
    if stats.sent != manifest["total"]:
        problems.append(f"{stats.sent:,} documents read, the manifest announces {manifest['total']:,}")
    if info.get("doc_count") != stats.written:
        problems.append(f"the database holds {info.get('doc_count'):,} documents, "
                        f"{stats.written:,} were written")
    if problems:
        common.die("; ".join(problems))
    common.log(f"Results: {output}")


if __name__ == "__main__":
    main()
