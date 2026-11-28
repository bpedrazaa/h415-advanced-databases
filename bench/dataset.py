"""Number of DBLP documents a target holds, for `bench.run load`.

    python -m bench.dataset --database mongodb|couchdb --target dblp

Prints {"count": N} (design documents of CouchDB and documents left by a
stopped run excluded); 0 if the database does not exist yet.
"""

import argparse
import json

from bench.dblp_queries import target as make_target
from bench.dblp_workload import WRITE_PREFIX, document_count


def count(database, name):
    target = make_target(database, name)
    if database == "couchdb":
        response = target.couch.request("GET", target.db)
        if response.status_code == 404:
            return 0
        leftovers = len(target._get("_all_docs", startkey=json.dumps(WRITE_PREFIX),
                                    endkey=json.dumps(WRITE_PREFIX + "￰"))["rows"])
    elif database == "postgres":
        leftovers = target.conn.execute(
            f"SELECT count(*) FROM {target.table} WHERE id LIKE %s",
            (f"{WRITE_PREFIX}%",)).fetchone()[0]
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
