"""Parameters of the DBLP queries, and their expected results, from the data.

    python -m bench.dblp_params --jsonl FILE --output FILE [--seed 415] [sizes...]

The parameters are drawn from the JSON Lines file with a fixed seed, and the
expected result of every query is computed from the same file, independently
of the databases: before measuring, the runner checks that each database
returns exactly these results (bench/dblp_workload.py), so that both answer
the same queries with the same results.

  point_read        --point-reads ids of documents drawn uniformly
  author_search     --authors authors: one author of each of the documents
  coauthors         drawn uniformly among those with an author (so an author
                    is drawn in proportion to their number of publications)
  year_type_filter  --filters (type, first year, last year) drawn uniformly
                    among the ranges of 1 to 3 years whose result has between
                    --filter-min and --filter-max documents (bounded results)
  per_year, top_venues, top_authors  no parameter
  writes            --write-batch documents drawn uniformly, used as templates

Two passes over the file: counts and draws, then the results of the drawn
parameters. With --cache, the file is reused when it was computed from the
same JSON Lines file (SHA-256 of the manifest) with the same settings.
"""

import argparse
import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from bench.dblp_queries import coauthor_counts, signature, top, venue
from dblp import common

DEFAULT_SEED = 415
FILTER_RANGES = (1, 2, 3)


def draw_lines(total, size, seed, name):
    """size line numbers of range(total), for the draw `name` of `seed`."""
    return random.Random(f"{seed}-{name}").sample(range(total), min(size, total))


def iterate(jsonl):
    with open(jsonl, "rb") as f:
        for number, line in enumerate(f):
            yield number, json.loads(line)


def first_pass(jsonl, total, settings, seed):
    """Global counts, and the documents at the drawn line numbers."""
    point_lines = set(draw_lines(total, settings["point_reads"], seed, "point_read"))
    # More lines than authors wanted: some documents have no author.
    author_lines = draw_lines(total, settings["authors"] * 4, seed, "author")
    author_set = set(author_lines)
    write_lines = set(draw_lines(total, settings["write_batch"], seed, "write"))

    years, venues, authors, type_year = Counter(), Counter(), Counter(), Counter()
    drawn = {"point": [], "author": {}, "write": []}
    for number, document in iterate(jsonl):
        if "year" in document:
            years[document["year"]] += 1
            type_year[document["type"], document["year"]] += 1
        if venue(document):
            venues[venue(document)] += 1
        authors.update(set(document.get("author", ())))
        if number in point_lines:
            drawn["point"].append(document["_id"])
        if number in author_set:
            drawn["author"][number] = document.get("author", [])
        if number in write_lines:
            drawn["write"].append(document)
    return years, venues, authors, type_year, drawn


def draw_authors(drawn_authors, author_lines, count, seed):
    """One author of each drawn document that has one, in the order of the
    draw, without repeating an author."""
    rng = random.Random(f"{seed}-author-choice")
    chosen = []
    for number in author_lines:
        names = drawn_authors[number]
        if names:
            author = rng.choice(names)
            if author not in chosen:
                chosen.append(author)
        if len(chosen) == count:
            break
    return chosen


def draw_filters(type_year, settings, seed):
    """(type, from, to) ranges with a bounded number of results."""
    eligible = []
    for (doc_type, year) in sorted(type_year):
        for length in FILTER_RANGES:
            last = year + length - 1
            count = sum(type_year.get((doc_type, y), 0) for y in range(year, last + 1))
            if settings["filter_min"] <= count <= settings["filter_max"]:
                eligible.append((doc_type, year, last))
    eligible = sorted(set(eligible))
    chosen = random.Random(f"{seed}-filter").sample(eligible, min(settings["filters"], len(eligible)))
    return [{"type": t, "from": a, "to": b} for t, a, b in chosen]


def second_pass(jsonl, author_names, filters):
    """Documents of the drawn authors and filters."""
    by_author = defaultdict(list)
    by_filter = defaultdict(list)
    wanted = set(author_names)
    for _, document in iterate(jsonl):
        for author in wanted.intersection(document.get("author", ())):
            by_author[author].append(document)
        for i, f in enumerate(filters):
            if (document["type"] == f["type"] and "year" in document
                    and f["from"] <= document["year"] <= f["to"]):
                by_filter[i].append({"_id": document["_id"]})
    return by_author, by_filter


def compute(jsonl, total, settings, seed):
    years, venues, authors, type_year, drawn = first_pass(jsonl, total, settings, seed)
    author_lines = draw_lines(total, settings["authors"] * 4, seed, "author")
    author_names = draw_authors(drawn["author"], author_lines, settings["authors"], seed)
    filters = draw_filters(type_year, settings, seed)
    by_author, by_filter = second_pass(jsonl, author_names, filters)

    def with_expected(query, parameter, result):
        return {**parameter, "expected": signature(query, result)}

    point_ids = drawn["point"]
    return {
        "point_read": [with_expected("point_read", {"id": i}, [{"_id": i}]) for i in point_ids],
        "author_search": [with_expected("author_search", {"author": a},
                                        [{"_id": d["_id"]} for d in by_author[a]])
                          for a in author_names],
        "coauthors": [with_expected("coauthors", {"author": a},
                                    coauthor_counts(by_author[a], a))
                      for a in author_names],
        "year_type_filter": [with_expected("year_type_filter", f, by_filter[i])
                             for i, f in enumerate(filters)],
        "per_year": [with_expected("per_year", {}, dict(years))],
        "top_venues": [{**with_expected("top_venues", {}, top(venues.items())),
                        "top": top(venues.items())}],
        "top_authors": [{**with_expected("top_authors", {}, top(authors.items())),
                         "top": top(authors.items())}],
        "write_templates": drawn["write"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jsonl", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, help="reuse or store the parameters there")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--point-reads", type=int, default=100)
    parser.add_argument("--authors", type=int, default=20)
    parser.add_argument("--filters", type=int, default=20)
    parser.add_argument("--filter-min", type=int, default=100)
    parser.add_argument("--filter-max", type=int, default=10_000)
    parser.add_argument("--write-batch", type=int, default=1000)
    args = parser.parse_args(argv)

    manifest = common.load_manifest(args.jsonl)
    settings = {"point_reads": args.point_reads, "authors": args.authors,
                "filters": args.filters, "filter_min": args.filter_min,
                "filter_max": args.filter_max, "write_batch": args.write_batch}
    header = {"jsonl": args.jsonl.name, "jsonl_sha256": manifest["output"]["sha256"],
              "total": manifest["total"], "seed": args.seed, "settings": settings}

    if args.cache and args.cache.is_file():
        with open(args.cache, encoding="utf-8") as f:
            cached = json.load(f)
        if {key: cached.get(key) for key in header} == header:
            common.log(f"Parameters reused from {args.cache}")
            shutil.copyfile(args.cache, args.output)
            return

    common.log(f"Computing the parameters and expected results from {args.jsonl.name} "
               f"(two passes over {manifest['total']:,} documents)...")
    parameters = {**header, "created": common.now_iso(),
                  **compute(args.jsonl, manifest["total"], settings, args.seed)}
    common.write_json(args.output, parameters)
    if args.cache:
        shutil.copyfile(args.output, args.cache)
    counts = {q: len(v) for q, v in parameters.items() if isinstance(v, list)}
    common.log(f"Parameters: {counts}")


if __name__ == "__main__":
    main()
