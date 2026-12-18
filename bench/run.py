"""Runs the tasks of a plan (bench/plan.py), from the host, on any system.

The runner drives the infrastructure — only the measured database runs, it
restarts it before the cold series, and empties the page cache of the
containers' kernel when asked — and runs the measurements in the benchmark
client container. It records the metadata of the machine and of the
containers in meta.txt and shows the progress of the run (bench/progress.py).
`uv run bench run|load` (bench/cli.py) calls it.

Results go to results/<date>_<part>/ (test mode: results/dev-<date>_<part>/,
ignored by git): meta.txt, results.csv (format in bench/output.py), run.log,
and the raw files of the part. The report of the run (bench/analyze.py) goes
to results/<date>_report/.
"""

import datetime
import json
import subprocess

from bench import docker
from bench.output import ResultWriter
from bench.progress import parse_marker
from dblp import common

SAMPLE_TARGET = "dblp_sample"


class Runner:
    """Commands of one part, logged into its run directory."""

    def __init__(self, part, run_dir, tracker):
        self.part = part
        self.dir = run_dir
        self.dir.mkdir(parents=True)
        # The path the client sees (its working directory is the repository).
        self.client_dir = self.dir.relative_to(common.ROOT_DIR).as_posix()
        self.tracker = tracker
        self.log_file = open(self.dir / "run.log", "a", encoding="utf-8")
        tracker.add_run(self.dir)

    def log(self, message):
        line = f"[{datetime.datetime.now():%H:%M:%S}] {message}"
        self.tracker.log(line)
        self.log_file.write(line + "\n")
        self.log_file.flush()

    def run(self, command, capture=False):
        """Runs a command: progress markers go to the tracker, the rest of its
        output is shown (unless captured) and kept in run.log."""
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace",
                                   env=docker.compose_env(), cwd=common.ROOT_DIR)
        lines = []
        for line in process.stdout:
            marker = parse_marker(line)
            if marker:
                self.tracker.item(*marker)
                continue
            if line.startswith(("time=", " Container ", "Container ")):
                continue  # docker compose chatter
            lines.append(line)
            if not capture:
                self.tracker.log(line)
            self.log_file.write(line)
            self.log_file.flush()
        if process.wait() != 0:
            common.die(f"command failed ({process.returncode}): {' '.join(map(str, command))}")
        return "".join(lines) if capture else None

    def start_only(self, database):
        """Starts one database and stops the other (they share their CPUs)."""
        others = [db for db in (*docker.DATABASES, "postgres") if db != database]
        self.run(docker.compose("--profile", "postgres", "stop", *others))
        self.run(docker.compose("--profile", "postgres", "up", "-d", "--wait",
                                "--wait-timeout", "600", database))

    def restart(self, database, drop_caches):
        """Restarts a database before a cold measurement: its own caches are
        empty; with drop_caches, the page cache of the kernel too (a restart
        alone leaves the files of the database in it)."""
        self.run(docker.compose("--profile", "postgres", "stop", database))
        if drop_caches:
            self.run(docker.drop_caches_command())
        self.run(docker.compose("--profile", "postgres", "up", "-d", "--wait",
                                "--wait-timeout", "600", database))

    def client(self, *args, capture=False):
        return self.run(docker.compose("run", "--rm", "-e", "BENCH_PROGRESS=1", "client", *args),
                        capture=capture)

    def write_meta(self, config, parameters):
        power = common.power_state()
        problems = measurement_problems(power)
        if problems:
            self.log(f"WARNING: measurement conditions: {', '.join(problems)}")
        meta = {
            "date": common.now_iso(),
            "part": self.part,
            "mode": config["mode"],
            "config": config["source"],
            "databases": " ".join(config["run"]["databases"]),
            **parameters,
            **common.git_state(),
            **common.host_info(),
            **power,
            "measurement_conditions": "ok" if not problems else "; ".join(problems),
        }
        containers = {**docker.CONTAINERS, "postgres": "benchmark-postgres"}
        for database, container in containers.items():
            inspect = docker.run(["docker", "inspect", container, "--format",
                                  "{{.Config.Image}} {{.HostConfig.CpusetCpus}} {{.HostConfig.Memory}}"],
                                 check=False)
            image, cpuset, memory = (inspect.stdout.split() + ["unknown"] * 3)[:3]
            meta.update({f"{database}_image": image, f"{database}_cpuset": cpuset,
                         f"{database}_memory_bytes": memory})
        java = self.client("java", "-version", capture=True).strip().splitlines()
        resources = docker.resources()
        meta.update({
            "client_image": docker.run(["docker", "image", "inspect", docker.CLIENT_IMAGE,
                                        "--format", "{{.Id}}"], check=False).stdout.strip(),
            "client_cpuset": resources["CLIENT_CPUSET"],
            "client_memory": resources["CLIENT_MEMORY"],
            "java_version": next((line for line in java if "version" in line), "unknown"),
        })
        common.write_meta(self.dir / "meta.txt", meta)


def measurement_problems(power):
    problems = []
    if power["power_ac"] == "no":
        problems.append("not on AC power")
    if power["power_profile"] not in ("performance", "unknown"):
        problems.append(f"power profile {power['power_profile']}")
    return problems


def dataset(config):
    """(host path of the JSON Lines file, path the client sees, target database)."""
    settings = config["dblp"]
    if settings["dataset"] == "sample":
        jsonl = common.dblp_dir() / f"dblp-random-{settings['sample_size']}.jsonl"
        target = SAMPLE_TARGET
    else:
        jsonl, target = common.dblp_dir() / common.JSONL_NAME, "dblp"
    return jsonl, f"/dblp/{jsonl.name}", target


def load_command(database, client_jsonl, target, output):
    """Client arguments that load the JSON Lines into one database."""
    command = ["python", f"dblp/load_{database}.py", "--jsonl", client_jsonl,
               "--database", target]
    if database == "mongodb":
        command.append("--drop")
    elif database == "couchdb":
        command.append("--recreate")
    return [*command, "--output", output]


class Session:
    """A run: its tasks executed in order, one run directory per part."""

    def __init__(self, config, tasks, tracker, name=None):
        self.config = config
        self.tasks = tasks
        self.tracker = tracker
        prefix = "dev-" if config["mode"] == "test" else ""
        self.stamp = f"{prefix}{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}"
        self.name = name
        self.runners = {}
        self.analysis = None  # bench.analyze.Analysis, once a report is written

    def runner(self, part):
        if part not in self.runners:
            run_dir = common.ROOT_DIR / "results" / f"{self.stamp}_{self.name or part}"
            runner = self.runners[part] = Runner(part, run_dir, self.tracker)
            runner.log(f"{part.upper()} run ({self.config['mode']}): {run_dir}")
            if part == "ycsb":
                settings = self.config["ycsb"]
                runner.write_meta(self.config, {
                    "workloads": " ".join(settings["workloads"]), "records": settings["records"],
                    "operations": settings["operations"], "threads": settings["threads"],
                    "repetitions": settings["repetitions"], "cache": settings["cache"],
                    "drop_caches": self.config["run"]["drop_caches"],
                })
        return self.runners[part]

    def execute(self):
        for index, task in enumerate(self.tasks):
            self.tracker.start(index)
            runner = self.runner(task.part)
            runner.log(f"Step {index + 1}/{len(self.tasks)}: {task.label}")
            ACTIONS[task.action](self, runner, task)
            self.tracker.finish()

    # -- actions ---------------------------------------------------------------

    def start(self, runner, task):
        runner.start_only(task.args["database"])

    def restart(self, runner, task):
        runner.restart(task.args["database"], self.config["run"]["drop_caches"])

    def ycsb(self, runner, task):
        settings, args = self.config["ycsb"], task.args
        phases = ["--phases", args["phase"]] if "phase" in args else []
        runner.client("python", "-m", "bench.ycsb", "--database", args["database"],
                      "--run-dir", runner.client_dir, "--repetition", args["repetition"],
                      "--workloads", args["workload"], "--records", settings["records"],
                      "--operations", settings["operations"], "--threads", settings["threads"],
                      "--cache", args["cache"], *phases)

    def load(self, runner, task):
        load_dataset(runner, self.config, force=task.args.get("force", False))

    def params(self, runner, task):
        settings = self.config["dblp"]
        jsonl, client_jsonl, target = dataset(self.config)
        manifest = common.load_manifest(jsonl)
        runner.write_meta(self.config, {
            "jsonl": jsonl.name, "jsonl_sha256": manifest["output"]["sha256"],
            "documents": manifest["total"], "target": target, "dataset": settings["dataset"],
            "queries": " ".join(settings["queries"]) or "all", "steps": " ".join(settings["steps"]),
            **{key: settings[key] for key in ("repetitions", "warmup", "scan_params",
                                              "scan_repetitions", "write_repetitions",
                                              "write_batch", "cold_repetitions", "compaction",
                                              "ingest", "seed")},
            "drop_caches": self.config["run"]["drop_caches"],
        })
        runner.client("python", "-m", "bench.dblp_params", "--jsonl", client_jsonl,
                      "--output", f"{runner.client_dir}/params.json",
                      "--cache", f"{client_jsonl.rsplit('.', 1)[0]}.params.json",
                      "--seed", settings["seed"], "--write-batch", settings["write_batch"])

    def workload_command(self, runner, database):
        settings = self.config["dblp"]
        _, _, target = dataset(self.config)
        return ["python", "-m", "bench.dblp_workload", "--database", database,
                "--target", target, "--params", f"{runner.client_dir}/params.json",
                "--run-dir", runner.client_dir,
                *(["--queries", ",".join(settings["queries"])] if settings["queries"] else []),
                "--repetitions", settings["repetitions"], "--warmup", settings["warmup"],
                "--scan-params", settings["scan_params"],
                "--scan-repetitions", settings["scan_repetitions"],
                "--write-repetitions", settings["write_repetitions"],
                *([] if settings["compaction"] else ["--no-compact"])]

    def dblp(self, runner, task):
        runner.client(*self.workload_command(runner, task.args["database"]),
                      "--steps", task.args["step"])

    def cold(self, runner, task):
        args = task.args
        runner.client(*self.workload_command(runner, args["database"]), "--steps", "cold",
                      "--repetition", args["repetition"],
                      "--series", f"{args['query']}/{args['variant']}")

    def ingest(self, runner, task):
        database = task.args["database"]
        _, client_jsonl, target = dataset(self.config)
        output = f"{runner.client_dir}/ingest-{database}"
        runner.log(f"Ingest: {client_jsonl} into {database} {target} (emptied first)")
        runner.client(*load_command(database, client_jsonl, target, output))
        with open(runner.dir / f"ingest-{database}" / "load.json", encoding="utf-8") as f:
            load = json.load(f)
        results = ResultWriter(runner.dir, part="dblp")
        for metric, value, unit in (("duration_s", load["elapsed_s"], "s"),
                                    ("documents_per_s", load["documents_per_s"], "docs/s"),
                                    ("documents", load["documents_written"], "count")):
            results.write(database=database, workload="ingest", variant="bulk", phase="ingest",
                          repetition=1, metric=metric, value=value, unit=unit)

    def report(self, runner, task):
        """The report of the run so far (written again after each part)."""
        from bench import analyze
        run = analyze.run_of(self.stamp, [r.dir for r in self.runners.values()])
        self.analysis = analyze.write(run)
        runner.log(f"Report: {self.analysis.html}")


ACTIONS = {name: getattr(Session, name) for name in
           ("start", "restart", "ycsb", "load", "params", "dblp", "cold", "ingest", "report")}
ACTIONS["ycsb_phase"] = Session.ycsb


def load_dataset(runner, config, force):
    """Loads the DBLP data into each database that does not hold it yet (the
    random sample is drawn first if needed), then verifies the loads.

    A target that holds other documents is only replaced with force; a
    sample target is disposable and simply replaced."""
    jsonl, client_jsonl, target = dataset(config)
    sample = config["dblp"]["dataset"] == "sample"
    if sample and not jsonl.exists():
        if not (common.dblp_dir() / common.JSONL_NAME).exists():
            common.die("dblp.jsonl is missing: run `uv run bench data` first")
        runner.log(f"Drawing a random sample of {config['dblp']['sample_size']:,} documents")
        runner.client("python", "dblp/sample_jsonl.py", "--size", config["dblp"]["sample_size"])
    if not jsonl.exists():
        common.die(f"{jsonl} is missing: run `uv run bench data` first")
    manifest = common.load_manifest(jsonl)
    loaded = False
    for database in config["run"]["databases"]:
        runner.start_only(database)
        output = runner.client("python", "-m", "bench.dataset", "--database", database,
                               "--target", target, capture=True)
        count = json.loads(output.strip().splitlines()[-1])["count"]
        if count == manifest["total"] and not force and not sample:
            runner.log(f"{database}: {target} already holds the {count:,} documents")
            continue
        if count and not force and not sample:
            common.die(f"{database}: {target} holds {count:,} documents, not "
                       f"{manifest['total']:,}: `uv run bench load --force` empties it and loads it again")
        runner.client(*load_command(database, client_jsonl, target,
                                    f"{runner.client_dir}/load-{database}"))
        loaded = True
    if loaded:
        databases = list(config["run"]["databases"])
        runner.log("Verifying the loads (the selected databases run for it)")
        runner.run(docker.compose("--profile", "postgres", "up", "-d", "--wait",
                                  "--wait-timeout", "600", *databases))
        runner.client("python", "dblp/verify_load.py", "--jsonl", client_jsonl,
                      "--databases", " ".join(databases),
                      "--mongo-database", target, "--couchdb-database", target,
                      "--postgres-database", target,
                      "--output", f"{runner.client_dir}/verify")
