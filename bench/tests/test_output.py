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
