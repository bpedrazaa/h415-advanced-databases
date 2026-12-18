"""Tests of the final DBLP sample verification and download."""

import hashlib
import json
import shutil
import tarfile

import pytest

from bench import samples

SIZE = 1000


def write_sample(directory, content, digest):
    jsonl_name, manifest_name, params_name = samples.file_names(SIZE)
    (directory / jsonl_name).write_bytes(content)
    (directory / manifest_name).write_text(json.dumps({
        "source": {"file": "dblp.jsonl", "sha256": samples.SOURCE_SHA256},
        "output": {"file": jsonl_name, "size_bytes": len(content), "sha256": digest},
        "sample": {"size": SIZE, "seed": samples.SAMPLE_SEED},
        "total": SIZE,
    }), encoding="utf-8")
    (directory / params_name).write_text(json.dumps({
        "jsonl": jsonl_name,
        "jsonl_sha256": digest,
        "total": SIZE,
        "seed": samples.SAMPLE_SEED,
        "settings": samples.PARAM_SETTINGS,
    }), encoding="utf-8")


@pytest.fixture
def final_sample(tmp_path, monkeypatch):
    content = b'{"_id": "doc1", "type": "article", "year": 2020}\n'
    digest = hashlib.sha256(content).hexdigest()
    monkeypatch.setattr(samples, "JSONL_SHA256", {SIZE: digest})
    monkeypatch.setattr(samples, "SIZES", (SIZE,))
    directory = tmp_path / "dblp"
    directory.mkdir()
    write_sample(directory, content, digest)
    return directory, content, digest


def make_archive(tmp_path, directory):
    archive = tmp_path / "final-samples.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in samples.file_names(SIZE):
            tar.add(directory / name, arcname=name)
    return archive


def test_verify_accepts_the_final_files(final_sample):
    directory, _, _ = final_sample
    samples.verify_all(directory)


def test_verify_reports_a_missing_file(final_sample):
    directory, _, _ = final_sample
    (directory / samples.file_names(SIZE)[1]).unlink()
    with pytest.raises(samples.SampleError, match="missing"):
        samples.verify_all(directory)


def test_verify_rejects_a_wrong_hash(final_sample):
    directory, _, _ = final_sample
    (directory / samples.file_names(SIZE)[0]).write_bytes(b"another file\n")
    with pytest.raises(samples.SampleError, match="SHA-256"):
        samples.verify_all(directory)


def test_ensure_downloads_missing_samples(final_sample, tmp_path, monkeypatch):
    directory, content, _ = final_sample
    archive = make_archive(tmp_path, directory)
    for name in samples.file_names(SIZE):
        (directory / name).unlink()
    downloads = []

    def fake_download(destination):
        downloads.append(destination)
        shutil.copyfile(archive, destination)

    monkeypatch.setattr(samples, "download_archive", fake_download)
    samples.ensure_all(directory)

    assert downloads
    assert (directory / samples.file_names(SIZE)[0]).read_bytes() == content
    samples.verify_all(directory)


def test_ensure_rejects_a_wrong_existing_file(final_sample, monkeypatch):
    directory, _, _ = final_sample
    (directory / samples.file_names(SIZE)[0]).write_bytes(b"another file\n")
    monkeypatch.setattr(samples, "download_archive", lambda destination: pytest.fail("downloaded"))
    with pytest.raises(samples.SampleError, match="SHA-256"):
        samples.ensure_all(directory)


def test_ensure_verifies_the_extracted_files(final_sample, tmp_path, monkeypatch):
    directory, _, _ = final_sample
    (directory / samples.file_names(SIZE)[0]).write_bytes(b"another file\n")
    archive = make_archive(tmp_path, directory)
    target = tmp_path / "target"
    target.mkdir()
    monkeypatch.setattr(samples, "download_archive",
                        lambda destination: shutil.copyfile(archive, destination))
    with pytest.raises(samples.SampleError, match="SHA-256"):
        samples.ensure_all(target)
    assert not list(target.iterdir())


def test_download_archive_reads_the_release_asset(tmp_path, monkeypatch):
    source = tmp_path / "asset.tar.gz"
    source.write_bytes(b"release asset")
    monkeypatch.setattr(samples, "RELEASE_URL", source.as_uri())
    destination = tmp_path / "downloaded.tar.gz"
    samples.download_archive(destination)
    assert destination.read_bytes() == b"release asset"


@pytest.fixture
def legacy_sample(tmp_path, monkeypatch):
    old_content = b'{"_id": "old"}\n'
    new_content = b'{"_id": "new"}\n'
    old_digest = hashlib.sha256(old_content).hexdigest()
    new_digest = hashlib.sha256(new_content).hexdigest()
    monkeypatch.setattr(samples, "JSONL_SHA256", {SIZE: new_digest})
    monkeypatch.setattr(samples, "LEGACY_JSONL_SHA256", {SIZE: old_digest})
    monkeypatch.setattr(samples, "SIZES", (SIZE,))
    target = tmp_path / "target"
    target.mkdir()
    write_sample(target, old_content, old_digest)
    canonical = tmp_path / "canonical"
    canonical.mkdir()
    write_sample(canonical, new_content, new_digest)
    return target, canonical, make_archive(tmp_path, canonical)


def test_ensure_replaces_the_known_legacy_samples(legacy_sample, monkeypatch):
    target, canonical, archive = legacy_sample
    monkeypatch.setattr(samples, "download_archive",
                        lambda destination: shutil.copyfile(archive, destination))
    samples.ensure_all(target)
    samples.verify_all(target)
    for name in samples.file_names(SIZE):
        assert (target / name).read_bytes() == (canonical / name).read_bytes()


def test_ensure_rejects_an_unknown_jsonl_with_legacy_metadata(legacy_sample, monkeypatch):
    target, _, _ = legacy_sample
    (target / samples.file_names(SIZE)[0]).write_bytes(b"unknown\n")
    monkeypatch.setattr(samples, "download_archive", lambda destination: pytest.fail("downloaded"))
    with pytest.raises(samples.SampleError, match="SHA-256"):
        samples.ensure_all(target)
