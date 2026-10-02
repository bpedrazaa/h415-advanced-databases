"""Tests of the common CSV format."""

import pytest

from bench.output import FIELDS, ResultWriter, read_results


def test_rows_are_appended_under_one_header(tmp_path):
    writer = ResultWriter(tmp_path, part="dblp", database="mongodb")
    writer.write(workload="point_read", metric="latency_ms", value=1.5, unit="ms")
    ResultWriter(tmp_path, part="ycsb").write(database="couchdb", metric="x", value=2, unit="ms")
    lines = (tmp_path / "results.csv").read_text().splitlines()
    assert lines[0] == ",".join(FIELDS)
    assert len(lines) == 3
    rows = read_results(tmp_path / "results.csv")
    assert rows[0]["run"] == tmp_path.name and rows[0]["part"] == "dblp"
    assert rows[0]["value"] == 1.5 and rows[1]["database"] == "couchdb"
    assert rows[1]["sample"] == ""


def test_unknown_columns_are_rejected(tmp_path):
    with pytest.raises(ValueError):
        ResultWriter(tmp_path).write(latency=3)


def test_files_without_the_cache_column_are_read(tmp_path):
    old = "run,part,database,workload,variant,phase,operation,repetition,sample,metric,value,unit\n" \
          "r,dblp,mongodb,point_read,primary,query,,1,0,latency_ms,0.5,ms\n"
    (tmp_path / "results.csv").write_text(old)
    row = read_results(tmp_path / "results.csv")[0]
    assert row["cache"] == "" and row["value"] == 0.5
