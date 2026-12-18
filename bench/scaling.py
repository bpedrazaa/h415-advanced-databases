"""The four-size scaling series: run the size presets, file the results per
machine, and analyze them.

    uv run bench scaling --run       run 1K, 10K, 100K and 1M, then analyze
    uv run bench scaling             analyze the results already filed

Results are filed under results/<machine>/; the analysis writes the series,
fits, points and chart in a timestamped scaling directory there.
"""

import argparse
import os
import socket
import subprocess
import sys
from pathlib import Path

from bench import samples
from dblp import common

SIZES = ("1k", "10k", "100k", "1m")

FINAL_RESOURCES = {
    "DB_CPUSET": "4-5",
    "CLIENT_CPUSET": "6-7",
    "DB_MEMORY": "4096m",
    "CLIENT_MEMORY": "2048m",
    "MONGO_CACHE_GB": "1.5",
}


def run(command, env=None):
    return subprocess.run(command, cwd=common.ROOT_DIR, env=env).returncode


def final_environment():
    """The final resource profile, overriding the environment and docker/.env."""
    return {**os.environ, **FINAL_RESOURCES}


def file_new_run(results, machine_dir):
    """Move the newest top-level YCSB, DBLP and report directories into the
    machine directory."""
    runs = list(Path(results).glob("*_dblp"))
    if not runs:
        common.die(f"no DBLP run directory in {results}: cannot file the point")
    dblp = max(runs, key=lambda path: path.stat().st_mtime)
    stamp = dblp.name[:-len("_dblp")]
    for suffix in ("_ycsb", "_dblp", "_report"):
        source = Path(results) / f"{stamp}{suffix}"
        if source.exists():
            source.replace(Path(machine_dir) / source.name)


def analyze(machine_dir):
    return run([sys.executable, "analysis/scaling.py", "--results", str(machine_dir)])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", action="store_true",
                        help="run the four size presets before the analysis")
    parser.add_argument("--machine", default=socket.gethostname().lower(),
                        help="results directory name (default: this host)")
    args = parser.parse_args(argv)

    results = common.ROOT_DIR / "results"
    machine_dir = results / args.machine
    machine_dir.mkdir(parents=True, exist_ok=True)

    if args.run:
        try:
            samples.ensure_all()
        except samples.SampleError as e:
            common.die(str(e))
        environment = final_environment()
        for size in SIZES:
            common.log(f"Scaling point {size}: running")
            code = run([sys.executable, "-m", "bench.cli", "run", "custom",
                        "--config", f"bench/presets/sizes/{size}.toml", "--yes"],
                       env=environment)
            if code:
                common.die(f"scaling point {size} failed")
            file_new_run(results, machine_dir)

    return analyze(machine_dir)


if __name__ == "__main__":
    sys.exit(main())
