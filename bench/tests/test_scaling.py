"""Tests of the scaling-series filing helper."""

import os

import pytest

from bench import scaling


def test_file_new_run_moves_only_the_newest_run(tmp_path):
    results = tmp_path / "results"
    machine = results / "box"
    machine.mkdir(parents=True)
    old = "2026-01-01_00-00-00"
    new = "2026-01-02_00-00-00"
    for stamp, mtime in ((old, 1_000_000_000), (new, 1_000_000_100)):
        for suffix in ("_ycsb", "_dblp", "_report"):
            directory = results / f"{stamp}{suffix}"
            directory.mkdir()
        os.utime(results / f"{stamp}_dblp", (mtime, mtime))

    scaling.file_new_run(results, machine)

    assert (machine / f"{new}_ycsb").is_dir()
    assert (machine / f"{new}_dblp").is_dir()
    assert (machine / f"{new}_report").is_dir()
    assert (results / f"{old}_dblp").is_dir()
    assert not (results / f"{new}_ycsb").exists()
    assert scaling.SIZES == ("1k", "10k", "100k", "1m")


def test_file_new_run_requires_a_dblp_run(tmp_path):
    results = tmp_path / "results"
    machine = results / "box"
    machine.mkdir(parents=True)
    with pytest.raises(SystemExit):
        scaling.file_new_run(results, machine)


def test_final_environment_overrides_the_environment(monkeypatch):
    monkeypatch.setenv("DB_CPUSET", "0-1")
    monkeypatch.setenv("UNRELATED", "kept")
    env = scaling.final_environment()
    assert env["DB_CPUSET"] == "4-5"
    assert env["CLIENT_CPUSET"] == "6-7"
    assert env["DB_MEMORY"] == "4096m"
    assert env["CLIENT_MEMORY"] == "2048m"
    assert env["MONGO_CACHE_GB"] == "1.5"
    assert env["UNRELATED"] == "kept"


def test_scaling_run_uses_final_resources_and_verifies_samples(tmp_path, monkeypatch):
    monkeypatch.setattr(scaling.common, "ROOT_DIR", tmp_path)
    calls = []
    ensured = []

    def fake_run(command, env=None):
        calls.append((command, env))
        return 0

    monkeypatch.setattr(scaling, "run", fake_run)
    monkeypatch.setattr(scaling, "file_new_run", lambda results, machine: None)
    monkeypatch.setattr(scaling.samples, "ensure_all", lambda: ensured.append(True))
    monkeypatch.setenv("DB_CPUSET", "0-1")

    assert scaling.main(["--run", "--machine", "box"]) == 0

    assert ensured == [True]
    assert len(calls) == 5
    for command, env in calls[:4]:
        assert "--config" in command
        assert env["DB_CPUSET"] == "4-5"
        assert env["CLIENT_CPUSET"] == "6-7"
        assert env["DB_MEMORY"] == "4096m"
        assert env["CLIENT_MEMORY"] == "2048m"
        assert env["MONGO_CACHE_GB"] == "1.5"
    assert calls[-1][1] is None


def test_scaling_analysis_does_not_verify_samples_or_set_final_resources(tmp_path, monkeypatch):
    monkeypatch.setattr(scaling.common, "ROOT_DIR", tmp_path)
    calls, ensured = [], []
    monkeypatch.setattr(scaling, "run", lambda command, env=None: calls.append((command, env)) or 0)
    monkeypatch.setattr(scaling.samples, "ensure_all", lambda: ensured.append(True))

    assert scaling.main(["--machine", "box"]) == 0

    assert ensured == []
    assert len(calls) == 1 and calls[0][1] is None


def test_scaling_aborts_when_the_samples_are_wrong(tmp_path, monkeypatch):
    monkeypatch.setattr(scaling.common, "ROOT_DIR", tmp_path)

    def wrong_samples():
        raise scaling.samples.SampleError("wrong sample")

    monkeypatch.setattr(scaling.samples, "ensure_all", wrong_samples)
    monkeypatch.setattr(scaling, "run", lambda command, env=None: pytest.fail("point started"))

    with pytest.raises(SystemExit):
        scaling.main(["--run", "--machine", "box"])
