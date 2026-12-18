"""Part A in the benchmark client: YCSB on one database, one repetition.

    python -m bench.ycsb --database mongodb --run-dir results/<run> --repetition 1
        [--workloads workloada,...] [--records N] [--operations N] [--threads N]

For every workload: the benchmark database is emptied, loaded (YCSB load
phase, every insert must succeed) and benchmarked (run phase; failed
operations are reported, not fatal). The YCSB workload files and measurements
are unchanged; only the connection settings differ (conf/*.properties for
MongoDB and CouchDB, the environment for PostgreSQL), since the client reaches
the databases on the Docker network.

The YCSB exports go to <run>/ycsb/<workload>/<database>/<phase>-<rep>.json,
and their measurements are added to <run>/results.csv.

Cold cache: the runner calls this step with --phases load, restarts the
database, then calls it with --phases run; with --cache cold, the exports
are named load-cold-<rep> and run-cold-<rep>, and the rows are marked cold.
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from analysis import results as ycsb_results
from bench.output import ResultWriter
from dblp import common

YCSB_HOME = common.ROOT_DIR / "YCSB-0.17.0"
CONF_DIR = common.ROOT_DIR / "conf"
DATABASES = ("mongodb", "couchdb", "postgres")
DEFAULT_WORKLOADS = ("workloada", "workloadb", "workloadc", "workloadd", "workloade", "workloadf")
POSTGRES_LIB = Path("/opt/ycsb-postgresql/lib")
POSTGRES_BINDING = YCSB_HOME / "postgrenosql/target/postgrenosql-binding-0.17.0.jar"
POSTGRES_CLIENT = "site.ycsb.postgrenosql.PostgreNoSQLDBClient"
POSTGRES_SCHEMA = "ycsb_benchmark"
EXPORTER = "site.ycsb.measurements.exporter.JSONArrayMeasurementsExporter"
STATUS = re.compile(r" \d+ sec: (\d+) operations")

# Measurements of each operation of a YCSB export: (YCSB name, metric, unit).
OPERATION_METRICS = [
    ("Operations", "operations", "count"),
    ("AverageLatency(us)", "latency_avg_us", "us"),
    ("MinLatency(us)", "latency_min_us", "us"),
    ("MaxLatency(us)", "latency_max_us", "us"),
    ("95thPercentileLatency(us)", "latency_p95_us", "us"),
    ("99thPercentileLatency(us)", "latency_p99_us", "us"),
]


def read_properties(path):
    properties = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            properties[key.strip()] = value.strip()
    return properties


def network_overrides(database):
    """Connection properties pointing to the databases on the Docker network
    instead of localhost; everything else comes from conf/<database>.properties."""
    if database == "postgres":
        user, password = common.credentials("POSTGRES_USER", "POSTGRES_PASSWORD")
        host = os.environ.get("POSTGRES_HOST", "postgres:5432")
        return {
            "postgrenosql.url": f"jdbc:postgresql://{host}/postgres?currentSchema={POSTGRES_SCHEMA}",
            "postgrenosql.user": user,
            "postgrenosql.passwd": password,
            "postgrenosql.autocommit": "true",
        }
    properties = read_properties(CONF_DIR / f"{database}.properties")
    if database == "mongodb":
        host = os.environ.get("MONGO_HOST", "mongodb:27017")
        url = re.sub(r"@[^/@]+/", f"@{host}/", properties["mongodb.url"], count=1)
        return {"mongodb.url": url}
    return {"couchdb.url": common.couchdb_url()}


def resolve_workload(name):
    for candidate in (Path(name), common.ROOT_DIR / "workloads" / name, YCSB_HOME / "workloads" / name):
        if candidate.is_file():
            return candidate.resolve()
    common.die(f"workload '{name}' not found")


def reset_database(database):
    """Empties the benchmark database (drops it, or deletes and creates it)."""
    if database == "postgres":
        import psycopg

        host, _, port = os.environ.get("POSTGRES_HOST", "postgres:5432").partition(":")
        user, password = common.credentials("POSTGRES_USER", "POSTGRES_PASSWORD")
        with psycopg.connect(host=host, port=int(port or 5432), dbname="postgres",
                             user=user, password=password) as connection:
            connection.execute(f"CREATE SCHEMA IF NOT EXISTS {POSTGRES_SCHEMA}")
            connection.execute(f"DROP TABLE IF EXISTS {POSTGRES_SCHEMA}.usertable")
            connection.execute(f"CREATE TABLE {POSTGRES_SCHEMA}.usertable "
                               "(ycsb_key VARCHAR(255) PRIMARY KEY, ycsb_value JSONB NOT NULL)")
        return
    properties = read_properties(CONF_DIR / f"{database}.properties")
    if database == "mongodb":
        name = properties.get("mongodb.database", "ycsb")
        common.mongosh_json(f"print(EJSON.stringify(db.getSiblingDB({name!r}).dropDatabase()))")
    else:
        couch = common.CouchDB()
        path = couch.db_path(properties.get("couchdb.database", "ycsb"))
        status = couch.request("DELETE", path).status_code
        if status not in (200, 202, 404):
            common.die(f"could not delete the CouchDB database (HTTP {status})")
        status = couch.request("PUT", path).status_code
        if status not in (201, 202, 412):
            common.die(f"could not create the CouchDB database (HTTP {status})")


def run_ycsb(phase, database, workload, prefix, records, operations, threads):
    """Runs one YCSB phase; the export is <prefix>.json, the output <prefix>.log.

    The network overrides go through a properties file, not -p: bin/ycsb.sh
    prints its command line, and the MongoDB URL holds the credentials.
    """
    with tempfile.NamedTemporaryFile("w", suffix=".properties", encoding="utf-8") as overrides:
        properties = network_overrides(database)
        if database == "postgres":
            properties = {key: value.replace(chr(92), chr(92) * 2).replace(" ", chr(92) + " ")
                          for key, value in properties.items()}
        overrides.write("".join(f"{key}={value}\n" for key, value in properties.items()))
        overrides.flush()
        if database == "postgres":
            classpath = f"{POSTGRES_BINDING}:{POSTGRES_LIB / '*'}"
            command = ["java", "-cp", classpath, "site.ycsb.Client",
                       "-db", POSTGRES_CLIENT, "-load" if phase == "load" else "-t"]
        else:
            command = [str(YCSB_HOME / "bin" / "ycsb.sh"), phase, database]
        command += ["-s", "-P", str(workload)]
        if database != "postgres":
            command += ["-P", str(CONF_DIR / f"{database}.properties")]
        command += ["-P", overrides.name,
                   "-p", f"recordcount={records}", "-p", f"operationcount={operations}",
                   "-threads", str(threads),
                   "-p", f"exporter={EXPORTER}", "-p", f"exportfile={prefix}.json"]
        item = f"{workload.name}/{phase}"
        total = records if phase == "load" else operations
        with open(f"{prefix}.log", "w", encoding="utf-8") as log, \
                subprocess.Popen(command, cwd=YCSB_HOME, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                 errors="replace") as result:
            for line in result.stdout:
                log.write(line)
                status = STATUS.search(line)  # every 10 s with -s
                if status:
                    common.progress(item, min(int(status.group(1)), total), total)
        common.progress(item, total, total)
    if result.returncode != 0:
        common.die(f"YCSB {phase} failed on {database}, see {prefix}.log")
    return ycsb_results.load_metrics(f"{prefix}.json")


def result_rows(metrics):
    """(operation, metric, value, unit) of a YCSB export."""
    rows = [("OVERALL", "runtime_ms", metrics["OVERALL"]["RunTime(ms)"], "ms"),
            ("OVERALL", "throughput_ops_s", ycsb_results.throughput(metrics), "ops/s")]
    for operation in ycsb_results.operations(metrics):
        measures = metrics[operation]
        for name, metric, unit in OPERATION_METRICS:
            if name in measures:
                rows.append((operation, metric, measures[name], unit))
        codes = ycsb_results.return_codes(metrics, operation)
        rows.append((operation, "ok", codes.get("OK", 0), "count"))
        rows.append((operation, "failed", sum(n for c, n in codes.items() if c != "OK"), "count"))
    return rows


def run_phase(args, workload, directory, suffix, tag, results, failed_runs):
    common.log(f"{tag}: run ({args.operations:,} operations)")
    prefix = directory / f"run{suffix}-{args.repetition}"
    metrics = run_ycsb("run", args.database, workload, prefix,
                       args.records, args.operations, args.threads)
    # Failed operations are part of the results (e.g. CouchDB update
    # conflicts with several threads): reported, not fatal.
    if ycsb_results.failures(metrics):
        failed_runs.append(f"{tag}: {ycsb_results.failures(metrics)}")
    for operation, metric, value, unit in result_rows(metrics):
        results.write(workload=workload.name, phase="run", operation=operation,
                      metric=metric, value=value, unit=unit)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database", choices=DATABASES, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--repetition", type=int, required=True)
    parser.add_argument("--workloads", default=",".join(DEFAULT_WORKLOADS))
    parser.add_argument("--records", type=int, default=100_000)
    parser.add_argument("--operations", type=int, default=100_000)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--phases", default="load,run",
                        help="load (reset + load), run, or both (default)")
    parser.add_argument("--cache", choices=("warm", "cold"), default="warm",
                        help="label of the measurements (the runner restarts the database "
                             "between load and run for cold)")
    args = parser.parse_args(argv)
    phases = args.phases.split(",")
    suffix = "" if args.cache == "warm" else "-cold"
    # YCSB runs in YCSB-0.17.0/: its export path must be absolute.
    args.run_dir = args.run_dir.resolve()

    results = ResultWriter(args.run_dir, part="ycsb", database=args.database,
                           cache=args.cache, repetition=args.repetition)
    failed_runs = []
    for name in args.workloads.split(","):
        workload = resolve_workload(name)
        directory = args.run_dir / "ycsb" / workload.name / args.database
        directory.mkdir(parents=True, exist_ok=True)
        tag = f"[{args.repetition}] {workload.name} on {args.database} ({args.cache})"
        if "load" not in phases:
            run_phase(args, workload, directory, suffix, tag, results, failed_runs)
            continue

        common.log(f"{tag}: reset")
        reset_database(args.database)

        common.log(f"{tag}: load ({args.records:,} records)")
        prefix = directory / f"load{suffix}-{args.repetition}"
        metrics = run_ycsb("load", args.database, workload, prefix,
                           args.records, args.operations, args.threads)
        inserted = ycsb_results.return_codes(metrics, "INSERT").get("OK", 0)
        if inserted != args.records:
            common.die(f"{tag}: the load inserted {inserted:,} of {args.records:,} records, "
                       f"see {prefix}.log")
        for operation, metric, value, unit in result_rows(metrics):
            results.write(workload=workload.name, phase="load", operation=operation,
                          metric=metric, value=value, unit=unit)
        if "run" in phases:
            run_phase(args, workload, directory, suffix, tag, results, failed_runs)

    for message in failed_runs:
        common.log(f"WARNING: some operations did not succeed: {message}")


if __name__ == "__main__":
    sys.exit(main())
