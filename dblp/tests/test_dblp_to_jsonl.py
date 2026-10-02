"""Tests of dblp_to_jsonl.py on data/mini.xml, a small hand-written file
encoded in ISO-8859-1 with its own mini.dtd."""

import hashlib
import io
import json
import shutil
from pathlib import Path

import pytest
from lxml import etree

import common
import dblp_to_jsonl as conversion

DATA = Path(__file__).parent / "data"
MINI_COUNTS = {record_type: 1 for record_type in conversion.RECORD_TYPES}


@pytest.fixture(scope="module")
def converted():
    output = io.BytesIO()
    result = conversion.convert(DATA / "mini.xml", output)
    lines = output.getvalue().decode("utf-8").splitlines()
    return result, lines, {doc["_id"]: doc for doc in map(json.loads, lines)}


def convert_body(tmp_path, body):
    """Converts a test file made of the given records (with mini.dtd)."""
    shutil.copy(DATA / "mini.dtd", tmp_path)
    xml = tmp_path / "test.xml"
    xml.write_bytes(b'<?xml version="1.0" encoding="ISO-8859-1"?>\n'
                    b'<!DOCTYPE dblp SYSTEM "mini.dtd">\n<dblp>\n'
                    + body.encode("iso-8859-1") + b"\n</dblp>\n")
    output = io.BytesIO()
    conversion.convert(xml, output)
    return [json.loads(line) for line in output.getvalue().decode("utf-8").splitlines()]


def test_counts_and_www_records_are_skipped(converted):
    result, lines, documents = converted
    assert result["counts"] == MINI_COUNTS
    assert result["skipped"] == {"www": 2}
    assert len(lines) == 8
    assert not any(key.startswith("homepages/") for key in documents)


def test_iso_8859_1_text_and_entities(converted):
    _, _, documents = converted
    assert documents["journals/test/Muller23"]["author"] == [
        "Jürgen Müller", "Adão Silva", "René Dupont"]
    assert documents["phd/test/Stra24"]["author"] == ["Anna Straßer"]
    assert documents["conf/test/2017"]["publisher"][0] == "Gesellschaft für Informatik, Bonn"


def test_output_is_utf8_without_escapes(converted):
    _, lines, _ = converted
    article = next(line for line in lines if "Muller23" in line)
    assert "Jürgen Müller" in article and "\\u" not in article


def test_multivalued_fields_are_always_lists(converted):
    _, _, documents = converted
    paper = documents["conf/test/Single99"]
    for field in ("author", "pages", "cdrom", "crossref", "ee"):
        assert isinstance(paper[field], list) and len(paper[field]) == 1, field
    assert paper["cite"] == ["journals/test/Muller23", "..."]
    assert documents["books/test/Twice21"]["pages"] == ["I-XX, 1-636", "1-576"]
    assert documents["conf/test/2017"]["editor"] == ["First Editor", "Second Editor"]
    assert documents["phd/test/Stra24"]["school"] == ["ULB, Belgium", "KIT, Germany"]


def test_single_valued_fields_are_strings(converted):
    _, _, documents = converted
    article = documents["journals/test/Muller23"]
    for field in ("title", "journal", "volume", "number"):
        assert isinstance(article[field], str), field


def test_inline_markup_in_titles_keeps_all_the_text(converted):
    _, _, documents = converted
    assert documents["journals/test/Muller23"]["title"] == "H2O and x2 growth in ® systems."


def test_texts_are_not_modified(converted):
    _, _, documents = converted
    assert documents["conf/test/Single99"]["title"] == "  Leading and trailing spaces  "
    # rel keeps its (empty) text: its attributes are dropped like all field attributes.
    assert documents["data/test/Set25"]["rel"] == ""


def test_field_attributes_are_dropped(converted):
    _, lines, documents = converted
    assert not any("orcid" in line or "0000-0002-0000-0001" in line for line in lines)
    assert documents["journals/test/Muller23"]["ee"] == [
        "https://doi.org/10.1000/1", "https://example.org/1"]


def test_year_is_an_integer_or_absent(converted):
    result, _, documents = converted
    year = documents["journals/test/Muller23"]["year"]
    assert year == 2023 and type(year) is int
    assert "year" not in documents["data/test/Set25"]
    assert result["documents_without_year"] == 1


def test_record_attributes(converted):
    _, _, documents = converted
    assert documents["journals/test/Muller23"]["publtype"] == ["informal", "withdrawn"]
    assert documents["reference/test/X14"]["publtype"] == ["encyclopedia"]
    assert "publtype" not in documents["conf/test/Single99"]
    assert documents["books/test/Twice21"]["cdate"] == "2021-01-01"
    assert documents["books/test/Twice21"]["mdate"] == "2021-07-17"


def test_complete_document(converted):
    _, _, documents = converted
    assert documents["phd/test/Stra24"] == {
        "_id": "phd/test/Stra24", "type": "phdthesis", "mdate": "2024-03-15",
        "author": ["Anna Straßer"], "title": "Eine Arbeit über Datenbanken",
        "series": "Test-Reihe", "publisher": ["Springer"],
        "school": ["ULB, Belgium", "KIT, Germany"], "year": 2024,
        "isbn": ["3-540-00000-0"], "note": ["a note"],
    }


def test_records_on_the_same_line(converted):
    _, _, documents = converted
    # </incollection><mastersthesis ...> share a line in mini.xml, as in dblp.xml.
    assert "ms/test/Minimal19" in documents and "reference/test/X14" in documents


@pytest.mark.parametrize("body, message", [
    ('<article key="a" mdate="2020-01-01"><title>A</title><title>B</title></article>',
     "field 'title' is repeated"),
    ('<article key="a" mdate="2020-01-01"><year>199x</year></article>',
     "year '199x' is not an integer"),
    ('<article key="a" mdate="2020-01-01"><year>2020</year><year>2021</year></article>',
     "field 'year' is repeated"),
    ('<article key="a" mdate="2020-01-01"><foo>x</foo></article>',
     "unexpected field 'foo'"),
    ('<article key="a" mdate="2020-01-01" rating="3"><title>A</title></article>',
     "unexpected record attribute 'rating'"),
    ('<article mdate="2020-01-01"><title>A</title></article>',
     "record without key"),
    ('<article key="a"><title>A</title></article>',
     "record without mdate"),
    ('<person key="p"><author>X</author></person>'
     '<article key="a" mdate="2020-01-01"><title>A</title></article>',
     "unexpected record type <person>"),
    ('<article key="a" mdate="2020-01-01"><title>A</title></article><person key="p"/>',
     "unexpected record type <person>"),
])
def test_anything_outside_the_schema_stops_the_conversion(tmp_path, body, message):
    with pytest.raises(conversion.ConversionError, match=message.replace("(", r"\(")):
        convert_body(tmp_path, body)


def test_undefined_entity_is_an_error(tmp_path):
    with pytest.raises(etree.XMLSyntaxError):
        convert_body(tmp_path, '<article key="a" mdate="2020-01-01"><title>&nosuch;</title></article>')


def test_limit(tmp_path):
    output = io.BytesIO()
    result = conversion.convert(DATA / "mini.xml", output, limit=3)
    assert sum(result["counts"].values()) == 3
    assert len(output.getvalue().splitlines()) == 3


def test_check_counts():
    assert conversion.check_counts(MINI_COUNTS, MINI_COUNTS) == []
    differences = conversion.check_counts({**MINI_COUNTS, "article": 2}, MINI_COUNTS)
    assert differences == ["article: 1 in the reference, 2 here"]


def test_only_a_large_loss_of_records_is_refused():
    reference = {"article": 100_000, "mastersthesis": 27}
    assert conversion.missing_records({"article": 101_000, "mastersthesis": 20}, reference) == []
    assert conversion.missing_records({"article": 91_000}, reference) == []  # tiny types: not checked
    assert conversion.missing_records({"article": 89_999, "mastersthesis": 27}, reference) == [
        "article: 89,999 instead of about 100,000"]


@pytest.fixture
def workdir(tmp_path):
    shutil.copy(DATA / "mini.xml", tmp_path)
    shutil.copy(DATA / "mini.dtd", tmp_path)
    return tmp_path


def test_main_writes_the_output_and_its_manifest(workdir, monkeypatch):
    monkeypatch.setattr(conversion, "EXPECTED_COUNTS", MINI_COUNTS)
    output = workdir / "out.jsonl"
    conversion.main(["--xml", str(workdir / "mini.xml"), "--output", str(output)])

    manifest = json.loads((workdir / "out.manifest.json").read_text())
    assert manifest["counts"] == MINI_COUNTS
    assert manifest["total"] == 8
    assert manifest["skipped"] == {"www": 2}
    assert manifest["count_check"] == "passed"
    assert manifest["output"]["sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()
    assert manifest["output"]["size_bytes"] == output.stat().st_size
    assert manifest["source"]["sha256"] == hashlib.sha256(
        (workdir / "mini.xml").read_bytes()).hexdigest()
    assert manifest["peak_rss_mb"] > 0
    assert not list(workdir.glob("*.part"))


def test_another_dump_is_reported_in_the_manifest(workdir, monkeypatch):
    # A newer dump: a few more articles than in the reference.
    monkeypatch.setattr(conversion, "EXPECTED_COUNTS", {**MINI_COUNTS, "article": MINI_COUNTS["article"] - 1})
    output = workdir / "out.jsonl"
    conversion.main(["--xml", str(workdir / "mini.xml"), "--output", str(output)])
    manifest = json.loads((workdir / "out.manifest.json").read_text())
    assert manifest["count_check"].startswith("another dump than the reference of 2026-09-26: article")
    assert output.exists()


def test_main_fails_when_far_fewer_publications_than_the_reference(workdir):
    # The real inventory (millions of records) is far above mini.xml: as a truncated file.
    with pytest.raises(SystemExit):
        conversion.main(["--xml", str(workdir / "mini.xml"), "--output", str(workdir / "out.jsonl")])
    assert not (workdir / "out.jsonl").exists()
    assert not (workdir / "out.manifest.json").exists()
    assert not list(workdir.glob("*.part"))


def test_main_does_not_overwrite_without_force(workdir, monkeypatch):
    monkeypatch.setattr(conversion, "EXPECTED_COUNTS", MINI_COUNTS)
    output = workdir / "out.jsonl"
    output.write_text("keep me")
    with pytest.raises(SystemExit):
        conversion.main(["--xml", str(workdir / "mini.xml"), "--output", str(output)])
    assert output.read_text() == "keep me"
    conversion.main(["--xml", str(workdir / "mini.xml"), "--output", str(output), "--force"])
    assert len(output.read_text().splitlines()) == 8


def test_dblp_dir_defaults_to_the_parent_of_the_repository(tmp_path, monkeypatch):
    monkeypatch.delenv("DBLP_DIR", raising=False)
    monkeypatch.chdir(tmp_path)  # must not depend on the current directory
    assert common.dblp_dir() == common.ROOT_DIR.parent
    assert (common.ROOT_DIR / "dblp" / "common.py").is_file()
    monkeypatch.setenv("DBLP_DIR", str(tmp_path))
    assert common.dblp_dir() == tmp_path.resolve()


def test_git_state_without_git(monkeypatch):
    monkeypatch.setenv("PATH", "/nonexistent")
    assert common.git_state() == {"git_commit": "unknown", "git_dirty": "unknown"}
