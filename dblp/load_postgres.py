"""Loads the DBLP JSON Lines file into PostgreSQL.

    python3 dblp/load_postgres.py [--jsonl FILE] [--database dblp] [--table publications]

Runs inside the benchmark client (POSTGRES_HOST, POSTGRES_USER and
POSTGRES_PASSWORD come from docker/docker-compose.yml). The target database
is dropped and created again, then the lines are COPYed into a temporary
table and inserted in one statement, so the jsonb document and the columns
the queries filter on (id, type, year, venue) are built server-side: the
measured time is the load, not the parsing.

Results: results/dblp/<date>_load-postgres/ (meta.txt, load.json).
"""

import argparse
import os
import shutil
import time
from pathlib import Path

import psycopg

import common

SCHEMA = """
    CREATE TABLE {table} (
        id    text primary key,
        type  text,
        year  int,
        venue text,
        doc   jsonb not null
    )
"""
INSERT = """
    INSERT INTO {table} (id, type, year, venue, doc)
    SELECT doc->>'_id',
           doc->>'type',
           (doc->>'year')::int,
           coalesce(nullif(doc->>'journal', ''), nullif(doc->>'booktitle', '')),
           doc
    FROM staging
"""
COUNT = "SELECT count(*) FROM {table}"
BYTES = "SELECT pg_total_relation_size('{table}'), pg_indexes_size('{table}')"


def connection(database):
    user, password = common.credentials("POSTGRES_USER", "POSTGRES_PASSWORD")
    host, _, port = os.environ.get("POSTGRES_HOST", "postgres:5432").partition(":")
    return psycopg.connect(host=host, port=int(port or 5432), user=user,
                           password=password, dbname=database, autocommit=True)


def recreate(database):
    """Drops the database if it exists and creates it again."""
    with connection("postgres") as conn:
        if conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,)).fetchone():
            conn.execute(f'DROP DATABASE "{database}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{database}"')


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jsonl", type=Path,
                        help=f"JSON Lines file (default: $DBLP_DIR/{common.JSONL_NAME})")
    parser.add_argument("--database", default="dblp", help="database (default: dblp)")
    parser.add_argument("--table", default="publications", help="table (default: publications)")
    parser.add_argument("--output", type=Path,
                        help="results directory (default: results/dblp/<date>_load-postgres)")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    jsonl = (args.jsonl or common.dblp_dir() / common.JSONL_NAME).resolve()
    manifest = common.load_manifest(jsonl)

    recreate(args.database)
    with connection(args.database) as conn:
        conn.execute(SCHEMA.format(table=args.table))
        version = conn.execute("SHOW server_version").fetchone()[0]

    if args.output and args.output.exists():
        shutil.rmtree(args.output)
    output = common.new_results_dir("load-postgres", args.output)
    common.write_meta(output / "meta.txt", {
        "date": common.now_iso(),
        "part": "dblp",
        "phase": "load",
        "database": "postgres",
        "target": f"{args.database}.{args.table}",
        "jsonl": jsonl.name,
        "jsonl_sha256": manifest["output"]["sha256"],
        "documents": manifest["total"],
        "postgres_version": version,
        **common.common_meta(),
    })

    common.log(f"Loading {manifest['total']:,} documents into PostgreSQL "
               f"{args.database}.{args.table}")
    started = time.monotonic()
    written = 0
    with connection(args.database) as conn:
        conn.execute("CREATE TEMP TABLE staging (doc jsonb) ON COMMIT PRESERVE ROWS")
        with open(jsonl, "rb") as f, conn.cursor() as cursor:
            with cursor.copy("COPY staging (doc) FROM STDIN") as copy:
                for line in f:
                    copy.write_row((line.rstrip(b"\n").decode("utf-8"),))
                    written += 1
                    if written % 50_000 == 0:
                        common.progress("load/postgres", written, manifest["total"])
            cursor.execute(INSERT.format(table=args.table))
        common.progress("load/postgres", manifest["total"], manifest["total"])
        data_bytes, index_bytes = conn.execute(BYTES.format(table=args.table)).fetchone()
        count = conn.execute(COUNT.format(table=args.table)).fetchone()[0]
    elapsed = time.monotonic() - started

    result = {
        "database": "postgres",
        "target": f"{args.database}.{args.table}",
        "documents_expected": manifest["total"],
        "documents_written": written,
        "elapsed_s": round(elapsed, 2),
        "documents_per_s": round(written / elapsed) if elapsed else None,
        "count": count,
        "sizes_bytes": {"data": data_bytes, "indexes": index_bytes},
    }
    common.write_json(output / "load.json", result)

    common.log(f"{written:,} documents written in {elapsed:,.1f} s "
               f"({result['documents_per_s']:,}/s)")
    problems = []
    if written != manifest["total"]:
        problems.append(f"{written:,} documents read, the manifest announces {manifest['total']:,}")
    if count != written:
        problems.append(f"the table holds {count:,} documents, {written:,} were inserted")
    if problems:
        common.die("; ".join(problems))
    common.log(f"Results: {output}")


if __name__ == "__main__":
    main()
