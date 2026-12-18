"""Tests of the parts of the loading and verification scripts that do not
need a database: batching, _bulk_docs bodies and responses, sampling and
comparisons."""

import io
import json

import pytest

import load_couchdb
import verify_load


@pytest.fixture
def jsonl(tmp_path):
    path = tmp_path / "docs.jsonl"
    lines = [json.dumps({"_id": f"k{i}", "type": "article", "year": 2000 + i},
                        ensure_ascii=False, separators=(",", ":")) for i in range(10)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_read_batches(jsonl):
    batches = list(load_couchdb.read_batches(jsonl, 4))
    assert [len(batch) for batch in batches] == [4, 4, 2]
    assert batches[0][0] == b'{"_id":"k0","type":"article","year":2000}'


def test_bulk_body_sends_the_lines_unchanged():
    lines = ['{"_id":"a","title":"Müller","year":2020}'.encode(), b'{"_id":"b"}']
    body = load_couchdb.bulk_body(lines)
    assert json.loads(body) == {"docs": [{"_id": "a", "title": "Müller", "year": 2020},
                                         {"_id": "b"}]}
    assert lines[0] in body


def test_bulk_stats_counts_every_failure():
    failures = io.StringIO()
    stats = load_couchdb.BulkStats(failures)
    stats.add(201, [{"ok": True, "id": "a", "rev": "1-x"},
                    {"id": "b", "error": "conflict", "reason": "Document update conflict."},
                    {"id": "c", "error": "forbidden", "reason": "no"}], 3)
    stats.add(202, [{"ok": True, "id": "d", "rev": "1-y"}, {"id": "e"}], 2)
    assert stats.sent == 5 and stats.written == 2 and stats.failed == 3
    assert stats.errors == {"conflict": 1, "forbidden": 1, "unexpected_result": 1}
    assert stats.statuses == {201: 1, 202: 1}
    logged = [json.loads(line) for line in failures.getvalue().splitlines()]
    assert [entry["id"] for entry in logged] == ["b", "c", "e"]


def test_bulk_stats_rejects_incomplete_responses():
    stats = load_couchdb.BulkStats(io.StringIO())
    with pytest.raises(ValueError):
        stats.add(201, [{"ok": True, "id": "a", "rev": "1-x"}], 2)


def test_sample_is_reproducible(jsonl):
    first = verify_load.sample_documents(jsonl, 10, 3, seed=415)
    assert first == verify_load.sample_documents(jsonl, 10, 3, seed=415)
    assert len(first) == 3
    assert first != verify_load.sample_documents(jsonl, 10, 3, seed=1)
    assert len(verify_load.sample_documents(jsonl, 10, 50, seed=415)) == 10


def test_canonical_keeps_types_apart():
    assert verify_load.canonical({"a": 1, "b": [1]}) == verify_load.canonical({"b": [1], "a": 1})
    assert verify_load.canonical({"year": 2023}) != verify_load.canonical({"year": 2023.0})
    assert verify_load.canonical({"pages": ["1"]}) != verify_load.canonical({"pages": "1"})


def test_differing_fields():
    expected = {"_id": "a", "author": ["X", "Y"], "year": 2020, "title": "T"}
    actual = {"_id": "a", "author": ["Y", "X"], "year": 2020.0, "extra": 1}
    assert verify_load.differing_fields(expected, actual) == ["author", "extra", "title", "year"]
    assert verify_load.differing_fields(expected, dict(expected)) == []


def test_year_type():
    assert verify_load.year_type({"year": 2020}) == "integer"
    assert verify_load.year_type({}) == "absent"
    assert verify_load.year_type({"year": 2020.0}) == "float"
    assert verify_load.year_type({"year": "2020"}) == "str"


def test_compare_counts():
    manifest = {"counts": {"article": 2, "book": 1}, "total": 3, "documents_without_year": 1}
    good = ({"article": 2, "book": 1}, {"integer": 2, "absent": 1})
    rows, ok = verify_load.compare_counts(manifest, {"mongodb": good, "couchdb": good})
    assert ok
    assert {row["check"] for row in rows} == {
        "type: article", "type: book", "total", "year: integer", "year: absent"}

    bad = ({"article": 2, "book": 1}, {"integer": 1, "float": 1, "absent": 1})
    rows, ok = verify_load.compare_counts(manifest, {"mongodb": good, "couchdb": bad})
    assert not ok
    assert next(r for r in rows if r["check"] == "year: float") == {
        "check": "year: float", "manifest": 0, "mongodb": 0, "couchdb": 1}

    rows, ok = verify_load.compare_counts(manifest, {"mongodb": good, "postgres": good})
    assert ok
    assert next(r for r in rows if r["check"] == "total")["postgres"] == 3


def test_compare_samples():
    source = {"a": {"_id": "a", "year": 2020}, "b": {"_id": "b", "year": 2021}}
    report = verify_load.compare_samples(source, {
        "mongodb": {"a": {"_id": "a", "year": 2020}, "b": {"_id": "b", "year": 2021}},
        "couchdb": {"a": {"_id": "a", "year": 2020.0}},
    })
    assert report["mongodb"] == {"identical": 2, "missing": [], "different": {}}
    assert report["couchdb"] == {"identical": 0, "missing": ["b"], "different": {"a": ["year"]}}
