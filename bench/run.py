"""Runs a benchmark, from the host.

    python3 -m bench.run ycsb [options]     part A: YCSB workloads
    python3 -m bench.run dblp [options]     part B: DBLP queries, indexes, writes

The runner drives the infrastructure from the host: only the measured
database runs (scripts/start-db.sh), and it records the metadata of the
machine (power state included) and of the containers. The measurements run
in the benchmark client container (docker compose run --rm client ...):
bench/ycsb.py and bench/dblp_workload.py. Both databases get the same
parameters.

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


# -- part A ------------------------------------------------------------------


def run_ycsb(args):
    runner = Runner("ycsb", args.output)
    databases = args.databases.split(",")
    runner.log(f"YCSB run: {runner.dir}")
    runner.write_meta("ycsb", databases, {
        "workloads": args.workloads.replace(",", " "), "records": args.records,
        "operations": args.operations, "threads": args.threads,
        "repetitions": args.repetitions,
    })
    for repetition in range(1, args.repetitions + 1):
        # Alternate the order of the databases between repetitions.
        order = databases if repetition % 2 else list(reversed(databases))
        for database in order:
            runner.start_only(database)
            runner.client("python", "-m", "bench.ycsb", "--database", database,
                          "--run-dir", runner.client_dir, "--repetition", repetition,
                          "--workloads", args.workloads, "--records", args.records,
                          "--operations", args.operations, "--threads", args.threads)
    runner.log(f"Done: {runner.dir}")


# -- part B ------------------------------------------------------------------


def run_dblp(args):
    jsonl = (args.jsonl or common.dblp_dir() / common.JSONL_NAME).resolve()
    manifest = common.load_manifest(jsonl)
    if common.dblp_dir() not in jsonl.parents:
        common.die(f"{jsonl} must be in DBLP_DIR ({common.dblp_dir()}), which the client sees at /dblp")
    client_jsonl = f"/dblp/{jsonl.relative_to(common.dblp_dir())}"
    databases = args.databases.split(",")

    runner = Runner("dblp", args.output)
    runner.log(f"DBLP run: {runner.dir}")
    settings = {
        "repetitions": args.repetitions, "warmup": args.warmup,
        "scan_params": args.scan_params, "scan_repetitions": args.scan_repetitions,
        "write_repetitions": args.write_repetitions, "write_batch": args.write_batch,
    }
    runner.write_meta("dblp", databases, {
        "jsonl": jsonl.name, "jsonl_sha256": manifest["output"]["sha256"],
        "documents": manifest["total"], "target": args.target,
        "queries": args.queries or "all", "steps": args.steps, "ingest": args.ingest,
        "seed": args.seed, **settings,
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
            ingest(runner, results, database, client_jsonl, args.target)
        runner.client("python", "-m", "bench.dblp_workload", "--database", database,
                      "--target", args.target, "--params", params,
                      "--run-dir", runner.client_dir, "--steps", args.steps,
                      *(["--queries", args.queries] if args.queries else []),
                      "--repetitions", args.repetitions, "--warmup", args.warmup,
                      "--scan-params", args.scan_params,
                      "--scan-repetitions", args.scan_repetitions,
                      "--write-repetitions", args.write_repetitions)
    runner.log(f"Done: {runner.dir}")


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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parts = parser.add_subparsers(dest="part", required=True)

    ycsb = parts.add_parser("ycsb", help="part A: YCSB workloads")
    ycsb.add_argument("--databases", default=",".join(DATABASES))
    ycsb.add_argument("--workloads", default="workloada,workloadb,workloadc,workloadd,workloade,workloadf")
    ycsb.add_argument("--records", type=int, default=100_000)
    ycsb.add_argument("--operations", type=int, default=100_000)
    ycsb.add_argument("--threads", type=int, default=1)
    ycsb.add_argument("--repetitions", type=int, default=3)
    ycsb.add_argument("--output", help="run directory (default: results/<date>_ycsb)")

    dblp = parts.add_parser("dblp", help="part B: DBLP queries, indexes and writes")
    dblp.add_argument("--databases", default=",".join(DATABASES))
    dblp.add_argument("--jsonl", type=Path, help=f"data set (default: $DBLP_DIR/{common.JSONL_NAME})")
    dblp.add_argument("--target", default="dblp", help="database name (default: dblp)")
    dblp.add_argument("--steps", default="prepare,noindex,build,index")
    dblp.add_argument("--queries", help="subset of the queries (default: all)")
    dblp.add_argument("--repetitions", type=int, default=10)
    dblp.add_argument("--warmup", type=int, default=1)
    dblp.add_argument("--scan-params", type=int, default=3)
    dblp.add_argument("--scan-repetitions", type=int, default=3)
    dblp.add_argument("--write-repetitions", type=int, default=10)
    dblp.add_argument("--write-batch", type=int, default=1000)
    dblp.add_argument("--seed", type=int, default=415)
    dblp.add_argument("--ingest", action="store_true",
                      help="first empty the target and load the whole file again (timed)")
    dblp.add_argument("--output", help="run directory (default: results/<date>_dblp)")

    args = parser.parse_args(argv)
    (run_ycsb if args.part == "ycsb" else run_dblp)(args)


if __name__ == "__main__":
    main()
