"""The PostgreSQL baseline of part B: one size, into a DBLP run directory.

    uv run bench postgres --config bench/presets/sizes/1k.toml --run-dir results/<stamp>_dblp

Starts the postgres service, stopping MongoDB and CouchDB first (the three
share their CPUs), loads the sample into `dblp_sample` and runs the steps of
the config in the benchmark client, with the same parameters, repetitions and
checks as the other two. The rows go to the same results.csv as the MongoDB
and CouchDB part of that run, so one point of the series keeps the three
databases together. Nothing is measured with the three databases up.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

from bench import config as configs
from bench import docker
from bench.run import dataset
from dblp import common


def line(text, log=None):
    stamp = f"[{time.strftime('%H:%M:%S')}] {text}"
    print(stamp)
    if log:
        log.write(stamp + "\n")
        log.flush()


def stream(command, log=None):
    """Runs a container command, its output in the terminal and in the log."""
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace",
                               env=docker.compose_env(), cwd=common.ROOT_DIR)
    for output in process.stdout:
        sys.stdout.write(output)
        sys.stdout.flush()
        if log:
            log.write(output)
            log.flush()
    if process.wait() != 0:
        common.die(f"command failed ({process.returncode}): {' '.join(map(str, command))}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, help="settings file of the point")
    parser.add_argument("--run-dir", required=True, type=Path,
                        help="the _dblp run directory of that point")
    args = parser.parse_args(argv)

    config = configs.load("custom", args.config)
    jsonl, client_jsonl, target = dataset(config)
    run_dir = args.run_dir.resolve()
    if not run_dir.is_dir() or not (run_dir / "params.json").exists():
        common.die(f"{run_dir} has no params.json: run the DBLP part of the point first")
    client_dir = run_dir.relative_to(common.ROOT_DIR).as_posix()
    settings = config["dblp"]

    meta = {}
    for text in (run_dir / "meta.txt").read_text(encoding="utf-8").splitlines():
        if "=" in text:
            key, value = text.split("=", 1)
            meta[key] = value
    if meta.get("config") != config["source"]:
        common.die(f"{run_dir} is a run of {meta.get('config')}, not of {config['source']}")
    if settings["dataset"] == "sample" and int(meta.get("documents", 0)) != settings["sample_size"]:
        common.die(f"{run_dir} holds {meta.get('documents')} documents, "
                   f"the config asks for {settings['sample_size']:,}")

    steps = [step for step in settings["steps"] if step != "cold"]
    with open(run_dir / "run.log", "a", encoding="utf-8") as log:
        line(f"postgres: steps {', '.join(steps)} on {jsonl.name}", log)
        line("postgres: stopping MongoDB and CouchDB, starting PostgreSQL", log)
        docker.run(docker.compose("stop", "mongodb", "couchdb"))
        docker.run(docker.compose("--profile", "postgres", "up", "-d", "--wait",
                                  "--wait-timeout", "120", "postgres"))

        try:
            started = time.perf_counter()
            stream(docker.compose("run", "--rm", "client", "python", "dblp/load_postgres.py",
                                  "--jsonl", client_jsonl, "--database", target,
                                  "--output", f"{client_dir}/load-postgres"), log)
            line(f"postgres: loaded in {time.perf_counter() - started:,.1f} s", log)

            workload = ["python", "-m", "bench.dblp_workload", "--database", "postgres",
                        "--target", target, "--params", f"{client_dir}/params.json",
                        "--run-dir", client_dir,
                        "--repetitions", str(settings["repetitions"]),
                        "--warmup", str(settings["warmup"]),
                        "--scan-params", str(settings["scan_params"]),
                        "--scan-repetitions", str(settings["scan_repetitions"]),
                        "--write-repetitions", str(settings["write_repetitions"]),
                        *(["--queries", ",".join(settings["queries"])]
                          if settings["queries"] else []),
                        *([] if settings["compaction"] else ["--no-compact"])]
            for step in steps:
                started = time.perf_counter()
                stream(docker.compose("run", "--rm", "client", *workload, "--steps", step), log)
                line(f"postgres: {step} in {time.perf_counter() - started:,.1f} s", log)
        finally:
            line("postgres: stopping the service", log)
            docker.run(docker.compose("stop", "postgres"))
            line("postgres: done", log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
