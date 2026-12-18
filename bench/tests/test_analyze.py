"""Tests of the analysis of a run (bench/analyze.py), on synthetic runs."""

import csv

import pytest

from bench import analyze
from bench.output import ResultWriter
from dblp import common


def make_part(results, name, part, meta, rows):
    directory = results / name
    directory.mkdir(parents=True)
    common.write_meta(directory / "meta.txt", {"part": part, **meta})
    writer = ResultWriter(directory, part=part)
    for row in rows:
        writer.write(**row)
    return directory


def ycsb_rows(values):
    """Run throughput of workloada, {database: [one value per repetition]}."""
    return [dict(database=db, workload="workloada", phase="run", operation="OVERALL", cache="warm",
                 repetition=i, metric="throughput_ops_s", value=v, unit="ops/s")
            for db, vs in values.items() for i, v in enumerate(vs, 1)]


def dblp_rows(latencies, query="author_search"):
    """{(database, variant): {parameter: [ms per repetition]}}."""
    return [dict(database=db, workload=query, variant=variant, phase="query", cache="warm",
                 repetition=i, sample=sample, metric="latency_ms", value=v, unit="ms")
            for (db, variant), samples in latencies.items()
            for sample, vs in samples.items() for i, v in enumerate(vs, 1)]


GOOD = {"mode": "normal", "measurement_conditions": "ok", "git_dirty": "no",
        "databases": "mongodb couchdb", "repetitions": 3, "date": "2026-10-03T10:00:00+02:00"}


# -- comparisons ------------------------------------------------------------------


def test_queries_are_compared_parameter_by_parameter():
    c = analyze.compare("dblp_index", "q", "q", "ms",
                        {"mongodb": {"0": [1.0, 1.1], "1": [5.0], "2": [2.0]},
                         "couchdb": {"0": [3.0], "1": [4.0], "2": [6.0]}})
    # medians of every execution: 1.55 against 4
    assert c.winner == "mongodb" and c.ratio == pytest.approx(4.0 / 1.55)
    assert c.detail == "2/3 parameters" and c.consistency == "uncertain"


def test_repetitions_clear_only_when_the_ranges_are_apart():
    apart = analyze.compare("ycsb_run", "a", "a", "ops",
                            {"mongodb": {"": [900, 950, 1000]}, "couchdb": {"": [300, 320, 340]}})
    assert apart.winner == "mongodb" and apart.better == "higher"  # throughput: higher wins
    assert apart.consistency == "clear" and "ranges apart" in apart.detail
    overlap = analyze.compare("ycsb_run", "a", "a", "ops",
                              {"mongodb": {"": [900, 400, 1000]}, "couchdb": {"": [300, 320, 500]}})
    assert overlap.consistency == "uncertain"


def test_single_measurements_and_ties():
    single = analyze.compare("dblp_index", "q", "q", "ms", {"mongodb": {"0": [2.0]},
                                                            "couchdb": {"0": [1.0]}})
    assert single.winner == "couchdb" and single.consistency == "single measurement"
    tie = analyze.compare("dblp_index", "q", "q", "ms", {"mongodb": {"0": [100.0]},
                                                         "couchdb": {"0": [103.0]}})
    assert tie.winner == "" and analyze.result_text(tie).startswith("top two about equal")
    alone = analyze.compare("dblp_index", "q", "q", "ms", {"mongodb": {"0": [1.0]}})
    assert alone.ratio is None and analyze.result_text(alone) == "–"


def test_each_database_at_its_best_and_full_scans_apart():
    rows = dblp_rows({("mongodb", "noindex"): {"0": [50.0]}, ("mongodb", "index"): {"0": [1.0]},
                      ("couchdb", "noindex"): {"0": [4000.0]}, ("couchdb", "mango"): {"0": [30.0]},
                      ("couchdb", "view"): {"0": [20.0]}}, query="year_type_filter")
    rows = [{**r, "run": "x", "part": "dblp", "operation": "", "unit": "ms"} for r in rows]
    comparisons = analyze.dblp_comparisons(rows, {}, {})
    indexed = next(c for c in comparisons if c.group == "dblp_index")
    assert indexed.variants == {"mongodb": "index", "couchdb": "view"}
    scans = next(c for c in comparisons if c.group == "dblp_noindex")
    assert scans.variants == {"mongodb": "noindex", "couchdb": "noindex"} and scans.ratio == 80


def test_findings_say_who_wins_how_often_and_by_how_much():
    comparisons = [analyze.compare("dblp_index", f"q{i}", f"q{i}", "ms",
                                   {"mongodb": {"0": [1.0]}, "couchdb": {"0": [r]}})
                   for i, r in enumerate((2.0, 3.0, 0.5))]
    lines = analyze.findings(comparisons)
    assert lines[0] == ("DBLP queries with indexes: MongoDB is faster on q0, q1 (2.0× to 3.0×); "
                        "CouchDB is faster on q2 (2.0×).")
    assert lines[-1].startswith("3 of 3 comparisons are uncertain")


# -- runs ------------------------------------------------------------------------


def test_runs_group_their_parts_and_come_latest_first(tmp_path):
    make_part(tmp_path, "2026-10-01_10-00-00_ycsb", "ycsb", {**GOOD, "date": "2026-10-01T10:00:00+02:00"},
              ycsb_rows({"mongodb": [1.0]}))
    make_part(tmp_path, "2026-10-01_10-00-00_dblp", "dblp", {**GOOD, "date": "2026-10-01T11:00:00+02:00"},
              dblp_rows({("mongodb", "index"): {"0": [1.0]}}))
    make_part(tmp_path, "2026-10-02_09-00-00_ycsb", "ycsb", GOOD, ycsb_rows({"mongodb": [1.0]}))
    (tmp_path / "dblp").mkdir()  # no results.csv: not a run
    runs = analyze.find_runs(tmp_path)
    assert [r.name for r in runs] == ["2026-10-02_09-00-00", "2026-10-01_10-00-00"]
    assert runs[1].parts == ["ycsb", "dblp"]
    assert analyze.select(runs, "2") is runs[1]
    assert analyze.select(runs, str(tmp_path / "2026-10-01_10-00-00_dblp") + "/") is runs[1]
    assert analyze.select(runs, "2026-10-02") is runs[0]
    with pytest.raises(analyze.NotFound, match="several"):
        analyze.select(runs, "2026-10")
    with pytest.raises(analyze.NotFound):
        analyze.select(runs, "3")


def test_verdict(tmp_path):
    rows = ycsb_rows({"mongodb": [1, 2, 3], "couchdb": [1, 2, 3]})
    meta = {**GOOD, "workloads": "workloada"}
    run = analyze.run_of("r", [make_part(tmp_path, "r_ycsb", "ycsb", meta, rows)])
    assert analyze.check(run, {"ycsb": analyze.read_results(run.dirs["ycsb"] / "results.csv")}).level == "yes"

    meta = {**GOOD, "mode": "test", "measurement_conditions": "not on AC power",
            "workloads": "workloada workloadb"}
    run = analyze.run_of("t", [make_part(tmp_path, "t_ycsb", "ycsb", meta, rows)])
    verdict = analyze.check(run, {"ycsb": analyze.read_results(run.dirs["ycsb"] / "results.csv")})
    assert verdict.level == "no"
    assert any("test mode" in r for r in verdict.reasons)
    assert any("not on AC power" in r for r in verdict.reasons)
    assert any("incomplete" in r and "workload B" in r for r in verdict.reasons)


def test_complete_with_both_caches(tmp_path):
    rows = [{**r, "cache": cache} for cache in ("warm", "cold")
            for r in ycsb_rows({"mongodb": [1, 2, 3], "couchdb": [1, 2, 3]})]
    meta = {**GOOD, "workloads": "workloada", "cache": "both"}
    directory = make_part(tmp_path, "b_ycsb", "ycsb", meta, rows)
    loaded = analyze.read_results(directory / "results.csv")
    assert analyze.missing_results("ycsb", analyze.report.read_meta(directory), loaded) == []
    warm_only = [r for r in loaded if r["cache"] == "warm"]
    assert analyze.missing_results("ycsb", analyze.report.read_meta(directory), warm_only) == [
        "MongoDB workload A cold", "CouchDB workload A cold"]


def test_report_and_exports_are_written(tmp_path):
    rows = ycsb_rows({"mongodb": [900, 950, 1000], "couchdb": [300, 320, 340]})
    meta = {**GOOD, "workloads": "workloada", "records": 1000}
    run = analyze.run_of("r", [make_part(tmp_path, "r_ycsb", "ycsb", meta, rows)])
    analysis = analyze.write(run, charts=False)
    out = tmp_path / "r_report"
    assert analysis.output == out
    for name in ("report.html", "report.md", "r.xlsx", "data/measurements.csv",
                 "data/summary.csv", "data/comparison.csv", "data/conditions.csv"):
        assert (out / name).is_file(), name
    html = (out / "report.html").read_text(encoding="utf-8")
    assert "Usable for the report: yes" in html and "MongoDB, 3.0× higher" in html
    with open(out / "data" / "measurements.csv", encoding="utf-8") as f:
        measured = list(csv.DictReader(f))
    assert len(measured) == 6 and measured[0]["run_name"] == "r" and measured[0]["mode"] == "normal"
    with open(out / "data" / "comparison.csv", encoding="utf-8") as f:
        compared = list(csv.DictReader(f))
    assert compared[0]["winner"] == "mongodb" and compared[0]["consistency"] == "clear"

    from openpyxl import load_workbook
    book = load_workbook(out / "r.xlsx")
    assert book.sheetnames == ["Read me", "At a glance", "Statistics", "Measurements", "Conditions"]
    assert book["Measurements"].cell(2, 14).value == 900  # numbers stay numbers


def test_three_systems_are_compared_and_reported(tmp_path):
    rows = ycsb_rows({"mongodb": [900, 950, 1000], "couchdb": [300, 320, 340],
                      "postgres": [600, 620, 650]})
    meta = {**GOOD, "databases": "mongodb couchdb postgres",
            "workloads": "workloada", "records": 1000}
    run = analyze.run_of("r", [make_part(tmp_path, "r_ycsb", "ycsb", meta, rows)])
    analysis = analyze.write(run, charts=False)
    comparison = analysis.comparisons[0]
    assert comparison.winner == "mongodb" and comparison.runner_up == "postgres"
    assert set(comparison.values) == {"mongodb", "couchdb", "postgres"}
    html = (tmp_path / "r_report" / "report.html").read_text(encoding="utf-8")
    assert "PostgreSQL (baseline)" in html
    assert "MongoDB, CouchDB and PostgreSQL" in html
    with open(tmp_path / "r_report" / "data" / "comparison.csv", encoding="utf-8") as f:
        compared = list(csv.DictReader(f))
    assert compared[0]["postgres"] and compared[0]["runner_up"] == "postgres"


def test_general_comparison_with_three_measures():
    c = analyze.compare("ycsb_run", "a", "a", "ms",
                        {"mongodb": {"0": [1.0]}, "couchdb": {"0": [2.0]},
                         "postgres": {"0": [4.0]}})
    assert c.winner == "mongodb" and c.runner_up == "couchdb"
    assert c.ratio == 2.0
    assert c.consistency == "single measurement"
    assert c.detail == "1 measurement each"


def test_noindex_keeps_the_databases_that_have_the_variant():
    rows = dblp_rows({("mongodb", "noindex"): {"0": [50.0]},
                      ("postgres", "noindex"): {"0": [40.0]},
                      ("mongodb", "index"): {"0": [1.0]},
                      ("postgres", "index"): {"0": [2.0]},
                      ("couchdb", "view"): {"0": [20.0]}}, query="per_year")
    rows = [{**r, "run": "x", "part": "dblp", "operation": "", "unit": "ms"} for r in rows]
    comparisons = analyze.dblp_comparisons(rows, {}, {})
    noindex = next(c for c in comparisons if c.group == "dblp_noindex")
    assert noindex.values == {"mongodb": 50.0, "postgres": 40.0}
    assert "couchdb" not in noindex.values


def test_a_two_database_report_does_not_claim_postgres(tmp_path):
    rows = ycsb_rows({"mongodb": [900, 950, 1000], "couchdb": [300, 320, 340]})
    meta = {**GOOD, "workloads": "workloada", "records": 1000}
    run = analyze.run_of("r", [make_part(tmp_path, "r_ycsb", "ycsb", meta, rows)])
    analyze.write(run, charts=False)
    html = (tmp_path / "r_report" / "report.html").read_text(encoding="utf-8")
    assert "MongoDB and CouchDB: run r" in html
    assert "MongoDB, CouchDB and PostgreSQL" not in html
    with open(tmp_path / "r_report" / "data" / "comparison.csv", encoding="utf-8") as f:
        header = next(csv.reader(f))
    assert "postgres" not in header
