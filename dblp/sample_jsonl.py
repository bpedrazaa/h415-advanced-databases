"""Draws a random sample of the DBLP JSON Lines file, with its manifest.

    python3 dblp/sample_jsonl.py --size N [--seed 415] [--jsonl FILE] [--output FILE]

N lines are drawn uniformly, with a fixed seed, from $DBLP_DIR/dblp.jsonl
(by default) and written unchanged, in file order, into
dblp-random-N.jsonl, with a manifest in the format of dblp_to_jsonl.py: the
loaders and verify_load.py work on it as on the complete file.

Unlike dblp_to_jsonl.py --limit (the first N publications, mostly
encyclopedia entries and data sets), the sample has the proportions of the
complete file.
"""

import argparse
import json
import random
from collections import Counter
from pathlib import Path

import common
from dblp_to_jsonl import RECORD_TYPES, HashingWriter

DEFAULT_SEED = 415


def sample(jsonl, total, size, seed, output):
    """Writes the lines at `size` line numbers drawn from range(total) into
    output (a binary file). Returns the counts per type and the number of
    documents without year."""
    chosen = set(random.Random(seed).sample(range(total), size))
    counts = Counter()
    without_year = 0
    with open(jsonl, "rb") as f:
        for number, line in enumerate(f):
            if number in chosen:
                document = json.loads(line)
                counts[document["type"]] += 1
                without_year += "year" not in document
                output.write(line)
    return {t: counts[t] for t in RECORD_TYPES}, without_year


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--size", type=int, required=True, help="number of documents")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help=f"default: {DEFAULT_SEED}")
    parser.add_argument("--jsonl", type=Path,
                        help=f"file to sample (default: $DBLP_DIR/{common.JSONL_NAME})")
    parser.add_argument("--output", type=Path,
                        help="output file (default: dblp-random-N.jsonl next to the input)")
    parser.add_argument("--force", action="store_true", help="overwrite an existing output")
    args = parser.parse_args(argv)

    jsonl = (args.jsonl or common.dblp_dir() / common.JSONL_NAME).resolve()
    source = common.load_manifest(jsonl)
    if not 0 < args.size <= source["total"]:
        common.die(f"--size must be between 1 and {source['total']:,}")
    output = (args.output or jsonl.with_name(f"dblp-random-{args.size}.jsonl")).resolve()
    if output.exists() and not args.force:
        common.die(f"{output} already exists (use --force to overwrite it)")

    git_state = common.git_state()
    common.log(f"Drawing {args.size:,} of {source['total']:,} documents (seed {args.seed})...")
    partial = output.with_name(output.name + ".part")
    with open(partial, "wb") as f:
        writer = HashingWriter(f)
        counts, without_year = sample(jsonl, source["total"], args.size, args.seed, writer)
    partial.replace(output)

    common.write_json(common.manifest_path(output), {
        "script": "dblp/sample_jsonl.py",
        "created": common.now_iso(),
        **git_state,
        "source": {"file": jsonl.name, "size_bytes": source["output"]["size_bytes"],
                   "sha256": source["output"]["sha256"]},
        "output": {"file": output.name, "size_bytes": writer.size,
                   "sha256": writer.sha256.hexdigest()},
        "sample": {"size": args.size, "seed": args.seed},
        "count_check": "skipped (random sample)",
        "counts": counts,
        "total": sum(counts.values()),
        "documents_without_year": without_year,
    })
    common.log(f"{output} ({writer.size / 1e6:,.0f} MB); counts: {counts}")


if __name__ == "__main__":
    main()
