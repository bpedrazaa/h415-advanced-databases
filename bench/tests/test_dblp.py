"""Tests of the parameters, expected results and signatures of part B."""

import json

from bench import dblp_params, dblp_queries
from bench.dblp_queries import signature

DOCUMENTS = [
    {"_id": "a1", "type": "article", "year": 2020, "author": ["A", "B"], "journal": "J1"},
    {"_id": "a2", "type": "article", "year": 2020, "author": ["A", "C"], "journal": "J1"},
    {"_id": "a3", "type": "article", "year": 2021, "author": ["B"], "journal": "J2"},
    {"_id": "i1", "type": "inproceedings", "year": 2020, "author": ["A", "A", "D"], "booktitle": "C1"},
    {"_id": "i2", "type": "inproceedings", "year": 2019, "author": ["D"], "booktitle": "C1"},
    {"_id": "d1", "type": "data", "author": ["E"]},
    {"_id": "p1", "type": "proceedings", "year": 2020, "editor": ["X"], "booktitle": "C1"},
]
SETTINGS = {"point_reads": 3, "authors": 3, "filters": 4, "filter_min": 1, "filter_max": 3,
            "write_batch": 2}


def write_jsonl(tmp_path):
    path = tmp_path / "docs.jsonl"
    path.write_text("".join(json.dumps(d) + "\n" for d in DOCUMENTS))
    (tmp_path / "docs.manifest.json").write_text(json.dumps(
        {"total": len(DOCUMENTS), "output": {"sha256": "x"}}))
    return path


def test_aggregations_count_each_publication_once(tmp_path):
    params = dblp_params.compute(write_jsonl(tmp_path), len(DOCUMENTS), SETTINGS, seed=1)
    assert params["per_year"][0]["expected"] == signature("per_year", {2019: 1, 2020: 4, 2021: 1})
    assert params["top_venues"][0]["top"] == [["C1", 3], ["J1", 2], ["J2", 1]]
    # A is listed twice in i1: 3 publications, not 4; B and D tie, by name.
    assert params["top_authors"][0]["top"] == [["A", 3], ["B", 2], ["D", 2], ["C", 1], ["E", 1]]


def test_author_parameters_and_their_results(tmp_path):
    params = dblp_params.compute(write_jsonl(tmp_path), len(DOCUMENTS), SETTINGS, seed=1)
    by_author = {"A": ["a1", "a2", "i1"], "B": ["a1", "a3"], "C": ["a2"], "D": ["i1", "i2"], "E": ["d1"]}
    coauthors = {"A": {"B": 1, "C": 1, "D": 1}, "B": {"A": 1}, "C": {"A": 1},
                 "D": {"A": 1}, "E": {}}
    authors = [p["author"] for p in params["author_search"]]
    assert len(authors) == len(set(authors)) == 3
    for search, co in zip(params["author_search"], params["coauthors"]):
        author = search["author"]
        assert co["author"] == author
        assert search["expected"] == signature("author_search", [{"_id": i} for i in by_author[author]])
        assert co["expected"] == signature("coauthors", coauthors[author])


def test_filter_parameters_have_bounded_results(tmp_path):
    params = dblp_params.compute(write_jsonl(tmp_path), len(DOCUMENTS), SETTINGS, seed=1)
    assert params["year_type_filter"]
    for f in params["year_type_filter"]:
        ids = [d["_id"] for d in DOCUMENTS if d["type"] == f["type"] and "year" in d
               and f["from"] <= d["year"] <= f["to"]]
        assert 1 <= len(ids) <= 3 and f["to"] - f["from"] < 3
        assert f["expected"] == signature("year_type_filter", [{"_id": i} for i in ids])


def test_parameters_are_reproducible(tmp_path):
    jsonl = write_jsonl(tmp_path)
    first = dblp_params.compute(jsonl, len(DOCUMENTS), SETTINGS, seed=1)
    assert first == dblp_params.compute(jsonl, len(DOCUMENTS), SETTINGS, seed=1)
    assert [p["id"] for p in first["point_read"]] != [] and len(first["write_templates"]) == 2


def test_main_reuses_the_cache_only_for_the_same_settings(tmp_path):
    jsonl = write_jsonl(tmp_path)
    options = ["--jsonl", str(jsonl), "--cache", str(tmp_path / "cache.json"),
               "--point-reads", "2", "--authors", "2", "--filters", "2", "--filter-min", "1",
               "--filter-max", "3", "--write-batch", "1"]
    dblp_params.main(options + ["--output", str(tmp_path / "a.json")])
    cache = tmp_path / "cache.json"
    cache.write_text(cache.read_text().replace('"created"', '"marker": 1, "created"'))
    dblp_params.main(options + ["--output", str(tmp_path / "b.json")])
    assert "marker" in (tmp_path / "b.json").read_text()        # reused
    dblp_params.main(options[:-2] + ["--write-batch", "2", "--output", str(tmp_path / "c.json")])
    assert "marker" not in (tmp_path / "c.json").read_text()    # other settings: recomputed


def test_signatures_ignore_order_but_not_content():
    docs = [{"_id": "b"}, {"_id": "a"}]
    assert signature("author_search", docs) == signature("author_search", docs[::-1])
    assert signature("author_search", docs) != signature("author_search", docs[:1])
    assert signature("per_year", {2020: 1, 2019: 2}) == signature("per_year", {2019: 2, 2020: 1})
    assert signature("per_year", {2020: 1}) != signature("per_year", {2020: 2})
    assert signature("top_authors", [["A", 2], ["B", 1]]) != signature("top_authors", [["B", 1], ["A", 2]])


def test_top_breaks_ties_by_name_and_coauthors_count_once():
    assert dblp_queries.top([("b", 2), ("a", 2), ("c", 3), ("d", 1)], n=3) == [["c", 3], ["a", 2], ["b", 2]]
    docs = [{"author": ["X", "Y", "Y"]}, {"author": ["X", "Z"]}, {"editor": ["X"]}]
    assert dblp_queries.coauthor_counts(docs, "X") == {"Y": 1, "Z": 1}
    assert dblp_queries.venue({"journal": "J", "booktitle": "B"}) == "J"
    assert dblp_queries.venue({"booktitle": "B"}) == "B" and dblp_queries.venue({}) is None


def test_couch_wait_sends_the_query_again_after_a_timeout():
    from bench import dblp_indexes

    class Response:
        def __init__(self, status, body):
            self.status_code, self.body, self.text = status, body, json.dumps(body)

        def json(self):
            return self.body

    class Couch:
        def __init__(self, responses):
            self.responses, self.calls = list(responses), 0

        def request(self, *args, **kwargs):
            self.calls += 1
            return self.responses.pop(0)

    class Target:
        db = "dblp"

        def __init__(self, responses):
            self.couch = Couch(responses)

    timeout = Response(500, {"error": "timeout", "reason": "..."})
    target = Target([timeout, timeout, Response(200, {"rows": []})])
    dblp_indexes.couch_wait(target, "by_year", "by_year")
    assert target.couch.calls == 3

    import pytest
    with pytest.raises(RuntimeError):
        dblp_indexes.couch_wait(Target([Response(404, {"error": "not_found"})]), "x", "x")
