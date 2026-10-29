"""Common output format of both parts: results.csv, one row per measured value.

A run directory (results/<date>_<part>/) holds meta.txt, results.csv and the
raw files of the part (YCSB exports, query parameters, plans...).

Columns of results.csv:

  run         name of the run directory
  part        ycsb | dblp
  database    mongodb | couchdb
  workload    YCSB workload (workloada...) or DBLP query / index / "writes"
  variant     DBLP: primary, noindex, index, mango, view; YCSB: empty
  phase       YCSB: load, run; DBLP: query, index_build, write, index_refresh,
              compaction, disk, ingest
  operation   YCSB: OVERALL, READ, UPDATE...; DBLP writes: insert, update, delete;
              index builds, compactions and sizes: the index or the data
  cache       warm (measured after the warm-up) or cold (right after a restart
              of the database); empty when it does not apply
  repetition  1..N
  sample      DBLP: index of the query parameter; YCSB: empty
  metric      e.g. latency_ms, results, throughput_ops_s, latency_p95_us, duration_s
  value       number
  unit        ms, us, s, ops/s, count, bytes
"""

import csv
from pathlib import Path

FIELDS = ["run", "part", "database", "workload", "variant", "phase", "operation",
          "cache", "repetition", "sample", "metric", "value", "unit"]
RESULTS_NAME = "results.csv"


class ResultWriter:
    """Appends rows to <run>/results.csv, one flushed line at a time, so that
    the rows of a run that stops halfway are kept."""

    def __init__(self, run_dir, **defaults):
        self.path = Path(run_dir) / RESULTS_NAME
        self.defaults = {"run": Path(run_dir).name, **defaults}

    def write(self, **row):
        row = {**self.defaults, **row}
        unknown = set(row) - set(FIELDS)
        if unknown:
            raise ValueError(f"unknown result columns: {sorted(unknown)}")
        new = not self.path.exists() or self.path.stat().st_size == 0
        with open(self.path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS, restval="")
            if new:
                writer.writeheader()
            writer.writerow(row)


def read_results(path):
    """Rows of a results.csv, with value as a float. Files written before a
    column existed get it empty."""
    with open(path, newline="", encoding="utf-8") as f:
        return [{**{field: "" for field in FIELDS}, **row, "value": float(row["value"])}
                for row in csv.DictReader(f)]
