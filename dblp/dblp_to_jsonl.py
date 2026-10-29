"""Converts dblp.xml into JSON Lines: one document per publication.

    python3 dblp/dblp_to_jsonl.py [--xml FILE] [--output FILE] [--limit N] [--force]

By default, reads $DBLP_DIR/dblp.xml (with the dblp.dtd next to it) and
writes $DBLP_DIR/dblp.jsonl and its manifest $DBLP_DIR/dblp.manifest.json.
The counts are compared with those of the reference dump (2026-09-26):
another dump is reported in the manifest, a truncated one is refused.
With --limit N, only the first N publications are converted, into
dblp-sample-N.jsonl, and the counts are not checked.

Document schema (the same documents are loaded in every database):

  _id        the record key, e.g. "journals/cacm/Knuth74"
  type       the element name: article, inproceedings, ...
  mdate      "YYYY-MM-DD" string; cdate too, when present
  publtype   list of the publtype tokens, when present
  year       integer, absent when the record has none
  LIST_FIELDS    always lists of strings, in document order
  STRING_FIELDS  strings

Field texts are complete: entities are resolved with the DTD and the inline
markup of titles (<i>, <sub>, ...) is removed, nothing else is changed.
Field attributes (orcid, ee type, ...) are dropped. www records (person
pages) are skipped. Anything outside this schema stops the conversion.
"""

import argparse
import hashlib
import json
import os
import platform
import re
import sys
import time
from collections import Counter
from pathlib import Path

from lxml import etree

import common

SCRIPT_VERSION = "1.0"

RECORD_TYPES = ("article", "inproceedings", "proceedings", "book", "incollection",
                "phdthesis", "mastersthesis", "data")
SKIPPED_TYPES = ("www",)

# Fields that appear several times in at least one record of the dump.
LIST_FIELDS = frozenset({"author", "editor", "ee", "cite", "note", "isbn", "school",
                         "cdrom", "pages", "url", "crossref", "publisher"})
# Fields that never repeat; "year" is converted to an integer.
STRING_FIELDS = frozenset({"title", "booktitle", "journal", "volume", "number", "month",
                           "series", "stream", "rel", "address", "publnr", "chapter"})
RECORD_ATTRIBUTES = frozenset({"key", "mdate", "cdate", "publtype"})

# Inventory of the reference dump (dblp.xml of 2026-09-26), on which the
# benchmark was developed. dblp.org publishes a new dump every day, with a few
# more publications: its differences are reported, not refused. A type that
# has lost more than a tenth of its records means a truncated file or a broken
# conversion, and stops it.
REFERENCE_DUMP = "2026-09-26"
MIN_SHARE, MIN_RECORDS = 0.9, 10_000   # checked for the types with >= MIN_RECORDS
EXPECTED_COUNTS = {
    "article": 4461976, "inproceedings": 3972553, "phdthesis": 157236,
    "incollection": 71215, "proceedings": 65566, "data": 27382, "book": 21645,
    "mastersthesis": 27,
}

YEAR = re.compile(r"[0-9]+")
PROGRESS_EVERY = 500_000


class ConversionError(Exception):
    pass


def convert_record(element):
    """Returns the document of a publication element."""
    key = element.get("key")
    if not key:
        raise ConversionError(f"<{element.tag}> record without key (line {element.sourceline})")
    for name in element.attrib:
        if name not in RECORD_ATTRIBUTES:
            raise ConversionError(f"{key}: unexpected record attribute '{name}'")
    if element.get("mdate") is None:
        raise ConversionError(f"{key}: record without mdate")

    document = {"_id": key, "type": element.tag, "mdate": element.get("mdate")}
    if element.get("cdate") is not None:
        document["cdate"] = element.get("cdate")
    if element.get("publtype") is not None:
        document["publtype"] = element.get("publtype").split()

    for field in element:
        name = field.tag
        if not isinstance(name, str):  # comment or processing instruction
            continue
        text = "".join(field.itertext())
        if name in LIST_FIELDS:
            document.setdefault(name, []).append(text)
        elif name in STRING_FIELDS or name == "year":
            if name in document:
                raise ConversionError(f"{key}: field '{name}' is repeated")
            if name == "year":
                if not YEAR.fullmatch(text):
                    raise ConversionError(f"{key}: year '{text}' is not an integer")
                document[name] = int(text)
            else:
                document[name] = text
        else:
            raise ConversionError(f"{key}: unexpected field '{name}'")
    return document


def _check_stray(element):
    """Records are removed once converted, so any other child of the root
    that is still there is an element of an unexpected type."""
    if isinstance(element.tag, str) and element.tag not in RECORD_TYPES + SKIPPED_TYPES:
        raise ConversionError(f"unexpected record type <{element.tag}> "
                              f"(line {element.sourceline})")


def convert(xml_path, output, limit=None):
    """Streams the records of xml_path into output (a binary file).

    Memory stays constant: every record is cleared once converted, and the
    records before it are removed from the tree.
    Returns {"counts": {type: n}, "skipped": {type: n}, "documents_without_year": n}.
    """
    counts = Counter()
    skipped = Counter()
    without_year = 0
    total = 0
    started = time.monotonic()

    # resolve_entities=True: since lxml 5 the default only resolves internal
    # entities, and with libxml2 >= 2.13 that rejects the parameter entities
    # of dblp.dtd (%field;). The DTD is a local file and no_network stays on.
    context = etree.iterparse(str(xml_path), events=("end",),
                              tag=RECORD_TYPES + SKIPPED_TYPES,
                              load_dtd=True, resolve_entities=True, huge_tree=True)
    root = None
    for _, element in context:
        if element.tag in SKIPPED_TYPES:
            skipped[element.tag] += 1
        else:
            document = convert_record(element)
            output.write(json.dumps(document, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8") + b"\n")
            counts[element.tag] += 1
            without_year += "year" not in document
            total += 1
            if total % PROGRESS_EVERY == 0:
                rate = total / (time.monotonic() - started)
                common.log(f"{total:,} publications ({rate:,.0f}/s)")

        element.clear(keep_tail=True)
        root = element.getparent()
        while root[0] is not element:
            _check_stray(root[0])
            del root[0]

        if limit is not None and total >= limit:
            break
    else:
        if root is not None:
            if root.tag != "dblp":
                raise ConversionError(f"unexpected root element <{root.tag}>")
            for element in root:
                _check_stray(element)
    del context

    return {"counts": {t: counts[t] for t in RECORD_TYPES},
            "skipped": {t: skipped[t] for t in SKIPPED_TYPES},
            "documents_without_year": without_year}


def check_counts(counts, expected=None):
    """Returns the differences with the reference inventory ([] if none)."""
    expected = EXPECTED_COUNTS if expected is None else expected
    return [f"{t}: {expected.get(t, 0):,} in the reference, {counts.get(t, 0):,} here"
            for t in sorted(set(expected) | set(counts))
            if counts.get(t, 0) != expected.get(t, 0)]


def missing_records(counts, expected=None):
    """The types with far fewer records than in the reference ([] if none)."""
    expected = EXPECTED_COUNTS if expected is None else expected
    return [f"{t}: {counts.get(t, 0):,} instead of about {n:,}"
            for t, n in sorted(expected.items())
            if n >= MIN_RECORDS and counts.get(t, 0) < MIN_SHARE * n]


class HashingWriter:
    """Binary file wrapper computing the size and SHA-256 of what is written."""

    def __init__(self, f):
        self.f = f
        self.sha256 = hashlib.sha256()
        self.size = 0

    def write(self, data):
        self.f.write(data)
        self.sha256.update(data)
        self.size += len(data)


def peak_rss():
    """Peak resident memory of this process, in MB (None where unavailable)."""
    try:
        import resource  # Unix only (the conversion runs in the Linux client)
    except ImportError:
        return None
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(8 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--xml", type=Path, help="DBLP XML file (default: $DBLP_DIR/dblp.xml)")
    parser.add_argument("--output", type=Path,
                        help="JSON Lines file (default: $DBLP_DIR/dblp.jsonl, "
                             "or dblp-sample-N.jsonl with --limit)")
    parser.add_argument("--limit", type=int,
                        help="convert only the first N publications (no count check)")
    parser.add_argument("--force", action="store_true", help="overwrite an existing output")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    xml_path = (args.xml or common.dblp_dir() / "dblp.xml").resolve()
    default_name = f"dblp-sample-{args.limit}.jsonl" if args.limit else common.JSONL_NAME
    output_path = (args.output or common.dblp_dir() / default_name).resolve()
    manifest = common.manifest_path(output_path)

    if not xml_path.is_file():
        common.die(f"{xml_path} not found (set DBLP_DIR or use --xml)")
    if not (xml_path.parent / "dblp.dtd").is_file() and xml_path.name == "dblp.xml":
        common.die(f"dblp.dtd must be next to {xml_path} (its entities are needed)")
    if output_path.exists() and not args.force:
        common.die(f"{output_path} already exists (use --force to overwrite it)")

    git_state = common.git_state()  # the code that ran, before anything changes
    common.log(f"Computing the SHA-256 of {xml_path.name}...")
    source = {"file": xml_path.name, "size_bytes": xml_path.stat().st_size,
              "sha256": file_sha256(xml_path)}

    common.log(f"Converting {xml_path} -> {output_path}")
    started = time.monotonic()
    partial = output_path.with_name(output_path.name + ".part")
    try:
        with open(partial, "wb") as f:
            writer = HashingWriter(f)
            result = convert(xml_path, writer, limit=args.limit)
    except (ConversionError, etree.XMLSyntaxError) as e:
        partial.unlink(missing_ok=True)
        common.die(f"conversion failed: {e}")
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    elapsed = time.monotonic() - started
    peak_rss_mb = peak_rss()

    if args.limit is None:
        missing = missing_records(result["counts"])
        if missing:
            partial.unlink()
            common.die(f"far fewer publications than in the dump of {REFERENCE_DUMP} (a truncated "
                       "file?):\n  " + "\n  ".join(missing))
        differences = check_counts(result["counts"])
        if differences:
            count_check = f"another dump than the reference of {REFERENCE_DUMP}: " + "; ".join(differences)
            common.log(f"Not the reference dump of {REFERENCE_DUMP} (normal for a newer download):\n  "
                       + "\n  ".join(differences))
        else:
            count_check = "passed"
    else:
        count_check = f"skipped (--limit {args.limit})"

    os.replace(partial, output_path)
    total = sum(result["counts"].values())
    common.write_json(manifest, {
        "script": "dblp/dblp_to_jsonl.py",
        "script_version": SCRIPT_VERSION,
        "created": common.now_iso(),
        **git_state,
        "source": source,
        "output": {"file": output_path.name, "size_bytes": writer.size,
                   "sha256": writer.sha256.hexdigest()},
        "limit": args.limit,
        "count_check": count_check,
        "counts": result["counts"],
        "total": total,
        "skipped": result["skipped"],
        "documents_without_year": result["documents_without_year"],
        "elapsed_s": round(elapsed, 1),
        "peak_rss_mb": round(peak_rss_mb, 1) if peak_rss_mb is not None else None,
        "python": platform.python_version(),
        "lxml": etree.__version__,
        "schema": {
            "list_fields": sorted(LIST_FIELDS),
            "string_fields": sorted(STRING_FIELDS),
            "integer_fields": ["year"],
            "record_attributes": ["mdate", "cdate", "publtype (list of tokens)"],
        },
    })

    common.log(f"{total:,} publications written in {elapsed:,.0f} s "
               f"({writer.size / 1e9:.2f} GB), peak RSS "
               f"{f'{peak_rss_mb:,.0f} MB' if peak_rss_mb is not None else 'n/a'}, "
               f"count check: {count_check}")
    common.log(f"Manifest: {manifest}")


if __name__ == "__main__":
    main()
