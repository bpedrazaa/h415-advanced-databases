"""Runs a benchmark, from the host.

    python3 -m bench.run load [options]     load the DBLP data into both databases, if needed
    python3 -m bench.run ycsb [options]     part A: YCSB workloads
    python3 -m bench.run dblp [options]     part B: DBLP queries, indexes, writes
    python3 -m bench.run report [RUN...]    statistics and charts (bench/report.py)

The runner drives the infrastructure from the host: only the measured
database runs (scripts/start-db.sh), it restarts it for cold-cache
measurements, and it records the metadata of the machine (power state
included) and of the containers. The measurements run in the benchmark
client container (docker compose run --rm client ...): bench/ycsb.py and
bench/dblp_workload.py. Both databases get the same parameters.

--sample runs on reduced data, to try things quickly: YCSB with 10,000
records and operations, 1 repetition; DBLP on a random sample of the
documents (100,000 by default, database dblp_sample, created by
`bench.run load --sample`) with fewer repetitions. Options given explicitly
override these settings.

Results go to results/<date>_<part>/: meta.txt, results.csv (format in
bench/output.py), run.log, and the raw files of the part. Run it from the
root of the repository, with docker/.env in place.
"""

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

from bench.output import ResultWriter
from dblp import common

COMPOSE = ["docker", "compose", "-f", str(common.COMPOSE_FILE)]
CONTAINERS = {"mongodb": "benchmark-mongodb", "couchdb": "benchmark-couchdb"}
DATABASES = tuple(CONTAINERS)

YCSB_DEFAULTS = {"records": 100_000, "operations": 100_000, "repetitions": 3}
YCSB_SAMPLE = {"records": 10_000, "operations": 10_000, "repetitions": 1}
DBLP_DEFAULTS = {"repetitions": 10, "warmup": 1, "scan_params": 3, "scan_repetitions": 3,
                 "write_repetitions": 10, "cold_repetitions": 3}
DBLP_SAMPLE = {"repetitions": 3, "warmup": 1, "scan_params": 1, "scan_repetitions": 1,
               "write_repetitions": 3, "cold_repetitions": 1}
SAMPLE_SIZE = 100_000
SAMPLE_TARGET = "dblp_sample"
DROP_CACHES = ["sudo", "-n", "tee", "/proc/sys/vm/drop_caches"]


class Runner:

    def __init__(self, part, output):
        name = f"{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}_{part}"
        self.dir = (Path(output) if output else common.ROOT_DIR / "results" / name).resolve()
        if common.ROOT_DIR not in self.dir.parents:
            common.die(f"the run directory must be inside the repository (the client sees "
                       f"it at /bench): {self.dir}")
        self.dir.mkdir(parents=True)
        # The path the client sees (its working directory is the repository).
        self.client_dir = str(self.dir.relative_to(common.ROOT_DIR))
        self.log_file = open(self.dir / "run.log", "a")

    def log(self, message):
        line = f"[{datetime.datetime.now():%H:%M:%S}] {message}"
        print(line, file=sys.stderr, flush=True)
        self.log_file.write(line + "\n")
        self.log_file.flush()

    def run(self, command, capture=False):
        """Runs a command, its output shown and kept in run.log."""
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, cwd=common.ROOT_DIR)
        lines = []
        for line in process.stdout:
            if line.startswith(("time=", " Container ", "Container ")):
                continue  # docker compose chatter
            lines.append(line)
            if not capture:
                sys.stderr.write(line)
            self.log_file.write(line)
            self.log_file.flush()
        if process.wait() != 0:
            common.die(f"command failed ({process.returncode}): {' '.join(map(str, command))}")
        return "".join(lines) if capture else None

    def start_only(self, database):
        self.log(f"Starting {database} alone")
        self.run([str(common.ROOT_DIR / "scripts" / "start-db.sh"), database])

    def restart(self, database, drop_caches):
        """Restarts a database before a cold measurement: its own caches are
        empty; with drop_caches, the page cache of the host as well (a
        restart alone leaves the files of the database in it)."""
        self.run(COMPOSE + ["stop", database])
        if drop_caches:
            drop_page_cache()
        self.run(COMPOSE + ["up", "-d", "--wait", "--wait-timeout", "600", database])

    def client(self, *args, capture=False):
        return self.run(COMPOSE + ["run", "--rm", "client", *map(str, args)], capture=capture)

    def write_meta(self, part, databases, parameters):
        power = common.power_state()
        problems = []
        if power["power_ac"] != "yes":
            problems.append("not on AC power")
        if power["power_profile"] not in ("performance", "unknown"):
            problems.append(f"power profile {power['power_profile']}")
        if problems:
            self.log(f"WARNING: measurement conditions: {', '.join(problems)}")

        client = json.loads(subprocess.run(
            COMPOSE + ["--profile", "client", "config", "--format", "json"],
            capture_output=True, text=True, check=True).stdout)["services"]["client"]
        java = self.client("java", "-version", capture=True).strip().splitlines()
        meta = {
            "date": common.now_iso(),
            "part": part,
            "databases": " ".join(databases),
            **parameters,
            **common.git_state(),
            **common.host_info(),
            **power,
            "measurement_conditions": "ok" if not problems else "; ".join(problems),
        }
        for database, container in CONTAINERS.items():
            inspect = subprocess.run(
                ["docker", "inspect", container, "--format",
                 "{{.Config.Image}} {{.HostConfig.CpusetCpus}} {{.HostConfig.Memory}}"],
                capture_output=True, text=True)
            image, cpuset, memory = (inspect.stdout.split() + ["unknown"] * 3)[:3]
            meta.update({f"{database}_image": image, f"{database}_cpuset": cpuset,
                         f"{database}_memory_bytes": memory})
        meta.update({
            "client_image": subprocess.run(
                ["docker", "image", "inspect", client["image"], "--format", "{{.Id}}"],
                capture_output=True, text=True).stdout.strip(),
            "client_cpuset": client.get("cpuset"),
            "client_memory_bytes": client.get("mem_limit"),
            "java_version": java[0] if java else "unknown",
        })
        common.write_meta(self.dir / "meta.txt", meta)


def drop_page_cache():
    subprocess.run(["sync"], check=True)
    result = subprocess.run(DROP_CACHES, input="3\n", text=True, capture_output=True)
    if result.returncode != 0:
        common.die(f"could not drop the page cache: {result.stderr.strip()}")


def check_drop_caches():
    """--drop-caches needs `sudo -n tee /proc/sys/vm/drop_caches` without a
    password: checked before anything runs."""
    if subprocess.run(["sudo", "-n", "-l", "tee", "/proc/sys/vm/drop_caches"],
                      capture_output=True).returncode != 0:
        common.die("--drop-caches: sudo must allow `tee /proc/sys/vm/drop_caches` without a "
                   "password, e.g. in /etc/sudoers.d/bench:\n"
                   f"  {subprocess.run(['id', '-un'], capture_output=True, text=True).stdout.strip()}"
                   " ALL=(root) NOPASSWD: /usr/bin/tee /proc/sys/vm/drop_caches")


def fill_defaults(args, defaults, sample_defaults):
    """Options left unset take the defaults of the full or of the sample run."""
    chosen = sample_defaults if args.sample else defaults
    for key, value in chosen.items():
        if getattr(args, key) is None:
            setattr(args, key, value)


# -- DBLP data ----------------------------------------------------------------


def dataset(args):
    """(host path of the JSON Lines file, path the client sees, target database)."""
    if getattr(args, "sample", None):
        jsonl = common.dblp_dir() / f"dblp-random-{args.sample}.jsonl"
    else:
        jsonl = (args.jsonl or common.dblp_dir() / common.JSONL_NAME).resolve()
    if common.dblp_dir() not in jsonl.parents:
        common.die(f"{jsonl} must be in DBLP_DIR ({common.dblp_dir()}), which the client sees at /dblp")
    target = args.target or (SAMPLE_TARGET if getattr(args, "sample", None) else "dblp")
    return jsonl, f"/dblp/{jsonl.relative_to(common.dblp_dir())}", target


def run_load(args):
    runner = Runner("load", args.output)
    jsonl, client_jsonl, target = dataset(args)
    if args.sample and not jsonl.exists():
        runner.log(f"Drawing a random sample of {args.sample:,} documents")
        runner.client("python", "dblp/sample_jsonl.py", "--size", args.sample)
    manifest = common.load_manifest(jsonl)
    databases = args.databases.split(",")
    runner.log(f"Load: {jsonl.name} ({manifest['total']:,} documents) into {target}")
    runner.write_meta("load", databases, {
        "jsonl": jsonl.name, "jsonl_sha256": manifest["output"]["sha256"],
        "documents": manifest["total"], "target": target})

    loaded = False
    for database in databases:
        runner.start_only(database)
        output = runner.client("python", "-m", "bench.dataset", "--database", database,
                               "--target", target, capture=True)
        count = json.loads(output.strip().splitlines()[-1])["count"]
        if count == manifest["total"] and not args.force:
            runner.log(f"{database}: {target} already holds the {count:,} documents")
            continue
        # A sample target is disposable: it is replaced by the sample asked for.
        if count and not args.force and not args.sample:
            common.die(f"{database}: {target} holds {count:,} documents, not "
                       f"{manifest['total']:,}: use --force to empty it and load it again")
        loader = f"dblp/load_{database}.py"
        empty = "--drop" if database == "mongodb" else "--recreate"
        runner.client("python", loader, "--jsonl", client_jsonl, "--database", target, empty,
                      "--output", f"{runner.client_dir}/load-{database}")
        loaded = True

    if loaded or args.verify:
        runner.log("Verifying the loads (both databases run for it)")
        runner.run(COMPOSE + ["up", "-d", "--wait", "--wait-timeout", "300", *DATABASES])
        runner.client("python", "dblp/verify_load.py", "--jsonl", client_jsonl,
                      "--mongo-database", target, "--couchdb-database", target,
                      "--output", f"{runner.client_dir}/verify")
    runner.log(f"Done: {runner.dir}")


# -- part A ------------------------------------------------------------------


def run_ycsb(args):
    fill_defaults(args, YCSB_DEFAULTS, YCSB_SAMPLE)
    if args.drop_caches:
        check_drop_caches()
    caches = ["warm", "cold"] if args.cache == "both" else [args.cache]
    runner = Runner("ycsb", args.output)
    databases = args.databases.split(",")
    runner.log(f"YCSB run: {runner.dir}")
    runner.write_meta("ycsb", databases, {
        "workloads": args.workloads.replace(",", " "), "records": args.records,
        "operations": args.operations, "threads": args.threads,
        "repetitions": args.repetitions, "sample": bool(args.sample),
        "cache": " ".join(caches), "drop_caches": args.drop_caches,
    })
    step = ["python", "-m", "bench.ycsb", "--run-dir", runner.client_dir,
            "--records", args.records, "--operations", args.operations, "--threads", args.threads]
    for repetition in range(1, args.repetitions + 1):
        # Alternate the order of the databases between repetitions.
        order = databases if repetition % 2 else list(reversed(databases))
        for database in order:
            runner.start_only(database)
            common_args = [*step, "--database", database, "--repetition", repetition]
            if "warm" in caches:
                runner.client(*common_args, "--workloads", args.workloads)
            if "cold" in caches:
                # Load, restart, run: each run starts with the caches empty.
                for workload in args.workloads.split(","):
                    runner.client(*common_args, "--workloads", workload,
                                  "--phases", "load", "--cache", "cold")
                    runner.restart(database, args.drop_caches)
                    runner.client(*common_args, "--workloads", workload,
                                  "--phases", "run", "--cache", "cold")
    runner.log(f"Done: {runner.dir}")


# -- part B ------------------------------------------------------------------


def run_dblp(args):
    fill_defaults(args, DBLP_DEFAULTS, DBLP_SAMPLE)
    if args.drop_caches:
        check_drop_caches()
    jsonl, client_jsonl, target = dataset(args)
    if not jsonl.exists():
        common.die(f"{jsonl} not found" + (f": run `bench.run load --sample {args.sample}`"
                                           if args.sample else ""))
    manifest = common.load_manifest(jsonl)
    databases = args.databases.split(",")
    steps = args.steps.split(",")
    client_steps = ",".join(s for s in steps if s != "cold")

    runner = Runner("dblp", args.output)
    runner.log(f"DBLP run: {runner.dir}")
    settings = {key: getattr(args, key) for key in DBLP_DEFAULTS}
    runner.write_meta("dblp", databases, {
        "jsonl": jsonl.name, "jsonl_sha256": manifest["output"]["sha256"],
        "documents": manifest["total"], "target": target, "sample": bool(args.sample),
        "queries": args.queries or "all", "steps": args.steps, "ingest": args.ingest,
        "seed": args.seed, "write_batch": args.write_batch, **settings,
        "compaction": not args.no_compact, "drop_caches": args.drop_caches,
    })

    params = f"{runner.client_dir}/params.json"
    cache = f"{client_jsonl.rsplit('.', 1)[0]}.params.json"
    runner.client("python", "-m", "bench.dblp_params", "--jsonl", client_jsonl,
                  "--output", params, "--cache", cache, "--seed", args.seed,
                  "--write-batch", args.write_batch)

    results = ResultWriter(runner.dir, part="dblp")
    for database in databases:
        runner.start_only(database)
        if args.ingest:
            ingest(runner, results, database, client_jsonl, target)
        workload = ["python", "-m", "bench.dblp_workload", "--database", database,
                    "--target", target, "--params", params, "--run-dir", runner.client_dir,
                    *(["--queries", args.queries] if args.queries else []),
                    "--repetitions", args.repetitions, "--warmup", args.warmup,
                    "--scan-params", args.scan_params,
                    "--scan-repetitions", args.scan_repetitions,
                    "--write-repetitions", args.write_repetitions,
                    *(["--no-compact"] if args.no_compact else [])]
        if client_steps:
            runner.client(*workload, "--steps", client_steps)
        if "cold" in steps and args.cold_repetitions:
            cold(runner, database, workload, args)
    runner.log(f"Done: {runner.dir}")


def cold(runner, database, workload, args):
    """Each (query, variant) of the index state, once over its parameters,
    right after a restart of the database, --cold-repetitions times."""
    output = runner.client(*workload, "--list-series", capture=True)
    series = json.loads(output.strip().splitlines()[-1])
    runner.log(f"Cold cache: {len(series)} series x {args.cold_repetitions} on {database}")
    for repetition in range(1, args.cold_repetitions + 1):
        for item in series:
            runner.restart(database, args.drop_caches)
            runner.client(*workload, "--steps", "cold", "--repetition", repetition,
                          "--series", f"{item['query']}/{item['variant']}")


def ingest(runner, results, database, client_jsonl, target):
    """Loads the whole file again (the target is emptied first), timed by the loader."""
    output = f"{runner.client_dir}/ingest-{database}"
    runner.log(f"Ingest: {client_jsonl} into {database} {target} (emptied first)")
    if database == "mongodb":
        runner.client("python", "dblp/load_mongodb.py", "--jsonl", client_jsonl,
                      "--database", target, "--drop", "--output", output)
    else:
        runner.client("python", "dblp/load_couchdb.py", "--jsonl", client_jsonl,
                      "--database", target, "--recreate", "--output", output)
    with open(runner.dir / f"ingest-{database}" / "load.json") as f:
        load = json.load(f)
    for metric, value, unit in (("duration_s", load["elapsed_s"], "s"),
                                ("documents_per_s", load["documents_per_s"], "docs/s"),
                                ("documents", load["documents_written"], "count")):
        results.write(database=database, workload="ingest", variant="bulk", phase="ingest",
                      repetition=1, metric=metric, value=value, unit=unit)


# -- report --------------------------------------------------------------------


def latest_runs():
    """The latest run of each part in results/ (development runs excluded)."""
    runs = []
    for part in ("ycsb", "dblp"):
        found = sorted(p for p in (common.ROOT_DIR / "results").glob(f"*_{part}")
                       if (p / "results.csv").exists())
        if found:
            runs.append(found[-1])
    return runs


def run_report(args):
    from bench import report
    runs = [Path(r) for r in args.runs] or latest_runs()
    if not runs:
        common.die("no run found in results/")
    report.main([str(r) for r in runs])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parts = parser.add_subparsers(dest="part", required=True)

    def sample_option(sub, help_text):
        sub.add_argument("--sample", type=int, nargs="?", const=SAMPLE_SIZE, default=None,
                         metavar="N", help=help_text)

    load = parts.add_parser("load", help="load the DBLP data into both databases, if needed")
    load.add_argument("--databases", default=",".join(DATABASES))
    load.add_argument("--jsonl", type=Path, help=f"data set (default: $DBLP_DIR/{common.JSONL_NAME})")
    load.add_argument("--target", help="database name (default: dblp, or dblp_sample)")
    sample_option(load, f"a random sample of N documents (default {SAMPLE_SIZE:,}), drawn if missing")
    load.add_argument("--force", action="store_true", help="empty the target and load it again")
    load.add_argument("--verify", action="store_true", help="verify even if nothing was loaded")
    load.add_argument("--output", help="run directory (default: results/<date>_load)")

    ycsb = parts.add_parser("ycsb", help="part A: YCSB workloads")
    ycsb.add_argument("--databases", default=",".join(DATABASES))
    ycsb.add_argument("--workloads", default="workloada,workloadb,workloadc,workloadd,workloade,workloadf")
    ycsb.add_argument("--records", type=int, help=f"default: {YCSB_DEFAULTS['records']:,}")
    ycsb.add_argument("--operations", type=int, help=f"default: {YCSB_DEFAULTS['operations']:,}")
    ycsb.add_argument("--threads", type=int, default=1)
    ycsb.add_argument("--repetitions", type=int, help=f"default: {YCSB_DEFAULTS['repetitions']}")
    ycsb.add_argument("--cache", choices=("warm", "cold", "both"), default="warm",
                      help="warm: run right after the load; cold: the database is restarted "
                           "between load and run (default: warm)")
    ycsb.add_argument("--drop-caches", action="store_true",
                      help="cold: also drop the page cache of the host (sudo, see README)")
    ycsb.add_argument("--sample", action="store_true",
                      help=f"quick run: {YCSB_SAMPLE['records']:,} records and operations, 1 repetition")
    ycsb.add_argument("--output", help="run directory (default: results/<date>_ycsb)")

    dblp = parts.add_parser("dblp", help="part B: DBLP queries, indexes and writes")
    dblp.add_argument("--databases", default=",".join(DATABASES))
    dblp.add_argument("--jsonl", type=Path, help=f"data set (default: $DBLP_DIR/{common.JSONL_NAME})")
    dblp.add_argument("--target", help="database name (default: dblp, or dblp_sample)")
    sample_option(dblp, f"run on the random sample of N documents (default {SAMPLE_SIZE:,}), "
                        "with fewer repetitions")
    dblp.add_argument("--steps", default="prepare,noindex,build,index,cold")
    dblp.add_argument("--queries", help="subset of the queries (default: all)")
    for key, value in DBLP_DEFAULTS.items():
        dblp.add_argument(f"--{key.replace('_', '-')}", type=int,
                          help=f"default: {value} (sample: {DBLP_SAMPLE[key]})")
    dblp.add_argument("--write-batch", type=int, default=1000)
    dblp.add_argument("--seed", type=int, default=415)
    dblp.add_argument("--no-compact", action="store_true",
                      help="measure the disk without compacting first")
    dblp.add_argument("--drop-caches", action="store_true",
                      help="cold: also drop the page cache of the host (sudo, see README)")
    dblp.add_argument("--ingest", action="store_true",
                      help="first empty the target and load the whole file again (timed)")
    dblp.add_argument("--output", help="run directory (default: results/<date>_dblp)")

    report = parts.add_parser("report", help="statistics and charts of runs")
    report.add_argument("runs", nargs="*",
                        help="run directories (default: the latest ycsb and dblp runs)")

    args = parser.parse_args(argv)
    {"load": run_load, "ycsb": run_ycsb, "dblp": run_dblp, "report": run_report}[args.part](args)


if __name__ == "__main__":
    main()
