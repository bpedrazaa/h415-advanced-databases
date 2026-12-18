"""Tests of the modes, the plan, the progress and the host helpers."""

import gzip
import json
import platform
import random

import pytest

from bench import config, docker, plan, progress
from dblp import common


# -- modes ----------------------------------------------------------------------


def test_normal_and_test_modes():
    normal, test = config.load("normal"), config.load("test")
    assert normal["run"]["databases"] == ["mongodb", "couchdb", "postgres"]
    assert test["run"]["databases"] == normal["run"]["databases"]
    assert normal["ycsb"]["records"] == 100_000 and normal["dblp"]["dataset"] == "full"
    assert test["ycsb"]["records"] == 1000 and test["dblp"]["dataset"] == "sample"
    assert test["ycsb"]["workloads"] == normal["ycsb"]["workloads"]  # inherited
    assert test["source"] == "bench/presets/test.toml"


def test_custom_mode_overrides_normal(tmp_path):
    path = tmp_path / "mine.toml"
    path.write_text('[run]\nparts = ["dblp"]\n[dblp]\nrepetitions = 4\nqueries = ["per_year"]\n')
    custom = config.load("custom", path)
    assert custom["run"]["parts"] == ["dblp"] and custom["dblp"]["repetitions"] == 4
    assert custom["dblp"]["scan_params"] == 3  # from normal


@pytest.mark.parametrize("text, message", [
    ("[dblp]\nrepetition = 4\n", "unknown key 'repetition'"),
    ("[other]\na = 1\n", "unknown section"),
    ("[ycsb]\nrecords = '100'\n", "must be a int"),
    ("[ycsb]\ncache = 'tepid'\n", "not among"),
    ("[run]\ndatabases = ['mysql']\n", "not among"),
    ("[ycsb]\nrecords = 0\n", "must be positive"),
    ("[dblp]\nrepetitions = -1\n", "must be >= 0"),
    ("[dblp\n", "Expected"),
])
def test_custom_mode_errors(tmp_path, text, message):
    path = tmp_path / "bad.toml"
    path.write_text(text)
    with pytest.raises(config.ConfigError, match=message):
        config.load("custom", path)


def test_missing_custom_file(tmp_path):
    with pytest.raises(config.ConfigError, match="custom.example.toml"):
        config.load("custom", tmp_path / "nope.toml")


def test_the_example_is_a_valid_custom_file():
    config.load("custom", config.EXAMPLE_CUSTOM)


# -- plan ---------------------------------------------------------------------------


def test_estimates_of_the_modes():
    normal = plan.build(config.load("normal"), plan.FULL_DOCUMENTS, params_cached=True)
    test = plan.build(config.load("test"), 100_000, params_cached=True)
    assert 8 * 3600 < plan.total(normal) < 16 * 3600
    assert 3.5 * 3600 < plan.total(normal, "ycsb") < 6 * 3600
    assert plan.total(test) < 20 * 60


def test_plan_items_have_the_keys_the_clients_report():
    tasks = plan.build(config.load("normal"), plan.FULL_DOCUMENTS)
    keys = {item.key for task in tasks for item in task.items}
    for key in ("workloada/load", "workloadf/run", "noindex/check", "noindex/author_search/noindex",
                "index/year_type_filter/mango", "index/year_type_filter/view",
                "index/year_type_filter/index", "build/author/author_1", "build/author/view",
                "build/author/authors_gin", "build/type_year/mango",
                "build/type_year/type_year_btree", "noindex/compaction", "index/compaction",
                "index/writes", "cold/point_read/primary", "cold/top_authors/view"):
        assert key in keys, key
    assert tasks[-1].action == "report"
    # One database at a time: every series of a database follows its start.
    starts = [t.args["database"] for t in tasks if t.action == "start" and t.part == "dblp"]
    assert starts == ["mongodb", "couchdb", "postgres"]


def test_cold_ycsb_restarts_between_load_and_run():
    settings = config.load("test")
    settings["ycsb"].update(cache="cold", workloads=["workloada"])
    actions = [t.action for t in plan.build(settings) if t.part == "ycsb"]
    assert actions[:4] == ["start", "ycsb_phase", "restart", "ycsb_phase"]


def test_duration_format():
    assert plan.duration(45) == "45 s" and plan.duration(750) == "12 min 30 s"
    assert plan.duration(3900) == "1 h 05 min"


# -- progress -------------------------------------------------------------------------


def make_tracker(tmp_path):
    tasks = [plan.Task("ycsb", "first", "start", {}, overhead=100),
             plan.Task("ycsb", "second", "ycsb", {}, [plan.Item("a", 100), plan.Item("b", 200)])]
    return tasks, progress.Tracker(tasks, "test", "x.toml", tmp_path / "progress.json", live=False)


def test_markers():
    assert progress.parse_marker('@@progress {"item": "a/b", "done": 3, "total": 10}\n') == ("a/b", 3, 10)
    assert progress.parse_marker("@@progress {broken") is None
    assert progress.parse_marker("plain output") is None


def test_progress_is_weighted_by_the_estimates(tmp_path, capsys):
    tasks, tracker = make_tracker(tmp_path)
    tracker.start(0)
    tracker.finish()
    tracker.start(1)
    assert tracker.snapshot()["percent"] == pytest.approx(25.0)   # 100 of 400
    tracker.item("a", 1, 2)
    assert tracker.snapshot()["percent"] == pytest.approx(37.5)   # + half of a
    tracker.item("b", 0, 10)                                      # a is over
    assert tracker.snapshot()["percent"] == pytest.approx(50.0)
    tracker.item("b", 10, 10)
    assert tracker.task_fraction() == pytest.approx(0.99)
    tracker.finish()
    tracker.close("finished")
    snap = json.loads((tmp_path / "progress.json").read_text())
    assert snap["state"] == "finished" and snap["percent"] == 100
    assert [h["label"] for h in snap["completed"]] == ["first", "second"]
    assert "[progress] step 2/2" in capsys.readouterr().out


def test_status_text(tmp_path):
    tasks, tracker = make_tracker(tmp_path)
    tracker.start(1)
    tracker.item("a", 1, 4)
    tracker.flush()
    text = progress.status(tmp_path / "progress.json")
    assert "Step 2/2: second · a" in text and "Total:" in text
    tracker.close("failed")
    assert "failed" in progress.status(tmp_path / "progress.json")
    assert "No run in progress" in progress.status(tmp_path / "none.json")


# -- load ----------------------------------------------------------------------------------


class FakeRunner:
    """Records the client commands of load_dataset without Docker."""

    def __init__(self):
        self.calls = []
        self.logs = []
        self.client_dir = "results/test"

    def start_only(self, database):
        pass

    def log(self, message):
        self.logs.append(message)

    def client(self, *args, capture=False):
        self.calls.append(args)
        if "bench.dataset" in args:
            return '{"count": 1000}\n'
        return ""

    def run(self, command, capture=False):
        pass


def test_sample_load_ignores_a_matching_count(tmp_path, monkeypatch):
    from bench import run as benchmark_run

    jsonl = tmp_path / "dblp-random-1000.jsonl"
    jsonl.write_text("{}\n", encoding="utf-8")
    (tmp_path / "dblp-random-1000.manifest.json").write_text(
        json.dumps({"total": 1000}), encoding="utf-8")
    monkeypatch.setattr(benchmark_run.common, "dblp_dir", lambda: tmp_path)
    settings = config.load("test")
    settings["dblp"]["sample_size"] = 1000
    runner = FakeRunner()

    benchmark_run.load_dataset(runner, settings, force=False)

    loaders = [args[1] for args in runner.calls if len(args) > 1
               and str(args[1]).startswith("dblp/load_")]
    assert loaders == ["dblp/load_mongodb.py", "dblp/load_couchdb.py",
                       "dblp/load_postgres.py"]
    assert not any("already holds" in message for message in runner.logs)
    assert any("dblp/verify_load.py" in args for args in runner.calls)


# -- host and Docker helpers --------------------------------------------------------------


def test_default_resources():
    assert docker.default_resources(16, 13_602_238_464) == {
        "DB_CPUSET": "8-11", "DB_MEMORY": "4096m", "MONGO_CACHE_GB": "1.5",
        "CLIENT_CPUSET": "12-15", "CLIENT_MEMORY": "2048m"}
    small = docker.default_resources(4, 8 * 2 ** 30)
    assert small["DB_CPUSET"] == "2" and small["CLIENT_CPUSET"] == "3"
    assert docker.default_resources(2, 4 * 2 ** 30)["DB_CPUSET"] == "0-1"


def resource_values(monkeypatch, env_file, environment):
    monkeypatch.setattr(docker, "read_env_file", lambda path=None: dict(env_file))
    for key in docker.RESOURCE_KEYS:
        monkeypatch.delenv(key, raising=False)
    for key, value in environment.items():
        monkeypatch.setenv(key, value)
    docker.compose_env.cache_clear()
    try:
        return docker.resources()
    finally:
        docker.compose_env.cache_clear()


def test_resources_take_the_environment_over_docker_env(monkeypatch):
    env_file = {"DB_CPUSET": "8-11", "DB_MEMORY": "4096m", "MONGO_CACHE_GB": "1.5",
                "CLIENT_CPUSET": "12-15", "CLIENT_MEMORY": "2048m"}
    values = resource_values(monkeypatch, env_file,
                             {"DB_CPUSET": "4-5", "DB_MEMORY": "1024m"})
    assert values == {"DB_CPUSET": "4-5", "DB_MEMORY": "1024m", "MONGO_CACHE_GB": "1.5",
                      "CLIENT_CPUSET": "12-15", "CLIENT_MEMORY": "2048m"}


def test_resources_fall_back_to_docker_env(monkeypatch):
    env_file = {"DB_CPUSET": "4-5", "DB_MEMORY": "4096m", "MONGO_CACHE_GB": "1.5",
                "CLIENT_CPUSET": "6-7", "CLIENT_MEMORY": "2048m"}
    assert resource_values(monkeypatch, env_file, {}) == env_file


def test_resources_fall_back_to_the_computed_defaults(monkeypatch):
    monkeypatch.setattr(docker, "docker_info", lambda: (16, 13_602_238_464))
    values = resource_values(monkeypatch, {}, {})
    assert values == docker.default_resources(16, 13_602_238_464)


def test_posix_tz():
    tz = docker.posix_tz()
    assert tz.startswith("LOCAL") and ":" in tz


def test_env_file(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# comment\nA=1\nB = 'two'  # note\n\nC=x=y\n")
    assert docker.read_env_file(path) == {"A": "1", "B": "two", "C": "x=y"}


def test_windows_power_scheme():
    out = "Power Scheme GUID: 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c  (Performances élevées)"
    assert common.windows_profile(out) == "performance"
    assert common.windows_profile("GUID: 381b4222-f694-41f0-9685-ff5bb260df2e (Balanced)") == "balanced"
    assert common.windows_profile("") == "unknown"


def test_macos_power_state(monkeypatch):
    outputs = {("pmset", "-g", "batt"): "Now drawing from 'AC Power'\n",
               ("pmset", "-g"): " lowpowermode         1\n"}
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(common, "_command", lambda *args: outputs.get(args, ""))
    state = common.power_state()
    assert state["power_ac"] == "yes" and state["power_profile"] == "low-power"


def test_host_info_without_affinity(monkeypatch):
    monkeypatch.delattr("os.sched_getaffinity", raising=False)
    info = common.host_info()
    assert info["cpus_available"] == info["cpu_count"]


# -- DBLP data --------------------------------------------------------------------


def test_uncompress_the_dump(tmp_path):
    from bench import cli
    archive = tmp_path / "dblp.xml.gz"
    with gzip.open(archive, "wb") as f:
        f.write(b"<dblp></dblp>")
    cli.uncompress(archive, tmp_path / "dblp.xml")
    assert (tmp_path / "dblp.xml").read_bytes() == b"<dblp></dblp>" and archive.exists()
    assert not list(tmp_path.glob("*.part"))


def test_uncompress_refuses_a_web_page_and_a_truncated_archive(tmp_path):
    from bench import cli
    page = tmp_path / "page.gz"
    page.write_text("<!doctype html><title>Making sure you're not a bot!</title>")
    with pytest.raises(SystemExit):
        cli.uncompress(page, tmp_path / "dblp.xml")
    truncated = tmp_path / "truncated.gz"
    complete = gzip.compress(random.randbytes(100_000))
    truncated.write_bytes(complete[:len(complete) // 2])  # an interrupted download
    with pytest.raises(SystemExit):
        cli.uncompress(truncated, tmp_path / "dblp.xml")
    assert not (tmp_path / "dblp.xml").exists() and not list(tmp_path.glob("*.part"))
