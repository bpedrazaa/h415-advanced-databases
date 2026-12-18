"""Number of DBLP documents a target holds, for `bench.run load`.

    python -m bench.dataset --database mongodb|couchdb|postgres --target dblp

Prints {"count": N} (design documents of CouchDB and documents left by a
stopped run excluded); 0 if the database or table does not exist yet.
"""

import argparse
import json
import os

from bench.dblp_queries import target as make_target
from bench.dblp_workload import WRITE_PREFIX, document_count


def postgres_database_exists(database):
    """Whether PostgreSQL has the target database, without connecting to it."""
    import psycopg
    from dblp import common

    user, password = common.credentials("POSTGRES_USER", "POSTGRES_PASSWORD")
    host, _, port = os.environ.get("POSTGRES_HOST", "postgres:5432").partition(":")
    with psycopg.connect(host=host, port=int(port or 5432), user=user,
                         password=password, dbname="postgres", autocommit=True) as connection:
        return connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (database,)).fetchone() is not None


def postgres_count(database):
    import psycopg

    if not postgres_database_exists(database):
        return 0
    target = make_target("postgres", database)
    try:
        leftovers = target.conn.execute(
            f"SELECT count(*) FROM {target.table} WHERE id LIKE %s",
            (f"{WRITE_PREFIX}%",)).fetchone()[0]
        return document_count(target) - leftovers
    except psycopg.errors.UndefinedTable:
        return 0
    finally:
        target.conn.close()


def count(database, name):
    if database == "postgres":
        return postgres_count(name)
    target = make_target(database, name)
    if database == "couchdb":
        response = target.couch.request("GET", target.db)
        if response.status_code == 404:
            return 0
        leftovers = len(target._get("_all_docs", startkey=json.dumps(WRITE_PREFIX),
                                    endkey=json.dumps(WRITE_PREFIX + "￰"))["rows"])
    else:
        leftovers = target.collection.count_documents({"_id": {"$regex": f"^{WRITE_PREFIX}"}})
    return document_count(target) - leftovers


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database", choices=("mongodb", "couchdb", "postgres"), required=True)
    parser.add_argument("--target", required=True)
    args = parser.parse_args(argv)
    print(json.dumps({"count": count(args.database, args.target)}))


if __name__ == "__main__":
    main()
