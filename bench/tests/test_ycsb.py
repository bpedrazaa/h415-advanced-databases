"""Tests of the part A step that need no database."""

from pathlib import Path

from analysis import results as ycsb_results
from bench import ycsb

EXPORT = Path(__file__).resolve().parent / "data" / "ycsb-workloada-mongodb-run-1.json"


def test_result_rows_of_a_ycsb_export():
    rows = ycsb.result_rows(ycsb_results.load_metrics(EXPORT))
    by_key = {(operation, metric): (value, unit) for operation, metric, value, unit in rows}
    assert by_key[("OVERALL", "throughput_ops_s")][1] == "ops/s"
    assert by_key[("OVERALL", "throughput_ops_s")][0] > 0
    for operation in ("READ", "UPDATE"):
        for metric in ("operations", "latency_avg_us", "latency_p95_us", "latency_p99_us",
                       "latency_min_us", "latency_max_us", "ok", "failed"):
            assert (operation, metric) in by_key
    assert by_key[("READ", "operations")][0] + by_key[("UPDATE", "operations")][0] == 100000
    assert by_key[("READ", "failed")][0] == 0


def test_postgres_overrides_use_the_jsonb_binding(monkeypatch):
    monkeypatch.setenv("POSTGRES_USER", "bench")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    monkeypatch.setenv("POSTGRES_HOST", "postgres:5432")
    assert ycsb.network_overrides("postgres") == {
        "postgrenosql.url": "jdbc:postgresql://postgres:5432/postgres?currentSchema=ycsb_benchmark",
        "postgrenosql.user": "bench",
        "postgrenosql.passwd": "secret",
        "postgrenosql.autocommit": "true",
    }


def test_network_overrides_keep_the_settings_of_conf(monkeypatch):
    monkeypatch.setenv("MONGO_HOST", "mongodb:27017")
    monkeypatch.setenv("COUCHDB_URL", "http://couchdb:5984")
    url = ycsb.network_overrides("mongodb")["mongodb.url"]
    conf = ycsb.read_properties(ycsb.CONF_DIR / "mongodb.properties")["mongodb.url"]
    assert "@mongodb:27017/" in url and "localhost" not in url
    assert url.split("@")[0] == conf.split("@")[0]      # same credentials
    assert url.split("/", 3)[3] == conf.split("/", 3)[3]  # same options (journal=true...)
    assert ycsb.network_overrides("couchdb") == {"couchdb.url": "http://couchdb:5984"}
