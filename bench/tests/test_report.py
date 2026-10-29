"""Tests of the statistics of bench/report.py."""

import pytest

from bench import report
from bench.output import ResultWriter, read_results


def test_percentile_interpolates_between_ranks():
    assert report.percentile([5], 95) == 5
    assert report.percentile([1, 2, 3, 4], 50) == 2.5
    assert report.percentile(list(range(1, 101)), 95) == pytest.approx(95.05)
    assert report.percentile([10, 0], 0) == 0 and report.percentile([10, 0], 100) == 10


def test_describe():
    stats = report.describe([3.0, 1.0, 2.0, 10.0])
    assert stats["n"] == 4 and stats["median"] == 2.5
    assert stats["min"] == 1 and stats["max"] == 10 and stats["mean"] == 4
    assert report.describe([7.0])["sd"] == 0


def test_summary_groups_and_old_rows_count_as_warm(tmp_path):
    writer = ResultWriter(tmp_path, part="dblp", database="mongodb")
    for value in (1.0, 3.0):
        writer.write(workload="point_read", variant="primary", phase="query", cache="warm",
                     metric="latency_ms", value=value, unit="ms")
    writer.write(workload="point_read", variant="primary", phase="query", cache="",
                 metric="latency_ms", value=2.0, unit="ms")
    writer.write(workload="point_read", variant="primary", phase="query", cache="cold",
                 metric="latency_ms", value=9.0, unit="ms")
    writer.write(workload="author", variant="index", phase="index_build",
                 metric="duration_s", value=5.0, unit="s")
    summary = report.summarize(read_results(tmp_path / "results.csv"))
    warm = report.lookup(summary, workload="point_read", cache="warm")
    assert [s["n"] for s in warm.values()] == [3]
    assert next(iter(warm.values()))["median"] == 2.0
    assert next(iter(report.lookup(summary, cache="cold").values()))["max"] == 9.0
    assert report.lookup(summary, phase="index_build")  # no cache: stays empty


def test_formatting():
    assert report.duration(0.316) == "316 µs" and report.duration(8.1) == "8.1 ms"
    assert report.duration(270_340) == "270 s" and report.duration(2_402) == "2.4 s"
    assert report.size(11_484_621_746) == "11.48 GB" and report.size_tick(1e8) == "100 MB"
