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
