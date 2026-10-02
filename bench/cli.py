"""The command of the benchmark, the same on Linux, Windows and macOS:

    uv run bench setup                 check Docker, create docker/.env, build the client
                                       image and YCSB, start the databases
    uv run bench data                  dblp.xml -> dblp.jsonl (in DBLP_DIR, once)
    uv run bench load [--sample [N]]   DBLP data into both databases if missing, verified
    uv run bench run test              every step on reduced data (~15 min): does it work?
    uv run bench run normal            the complete benchmark (~10 h)
    uv run bench run custom [--config FILE]
                                       your settings (custom.toml, see custom.example.toml)
    uv run bench status                progress of the run in progress (another terminal)
    uv run bench report [RUN...]       statistics and charts (latest runs by default)
    uv run bench test                  unit tests of the code (no database, < 1 s);
                                       not the test mode of the benchmark (`run test`)

`run` shows the plan and its estimated duration, asks for confirmation
(--yes skips it, --plan only shows it), then shows the progress live.
Only Docker and uv are needed on the machine: the databases and the
measurements run in Linux containers.
"""

import argparse
import datetime
import json
import re
import subprocess
import sys

from rich.console import Console
from rich.table import Table

from bench import config as configs
from bench import docker, plan, progress
from bench.run import Session, dataset
from dblp import common

console = Console(highlight=False)
YCSB_JARS = [common.ROOT_DIR / "YCSB-0.17.0" / binding / "target" for binding in ("mongodb", "couchdb")]


def stream(command):
    """Runs a command with the compose environment, its output in the terminal."""
    result = subprocess.run(command, env=docker.compose_env(), cwd=common.ROOT_DIR)
    if result.returncode != 0:
        common.die(f"command failed ({result.returncode}): {' '.join(map(str, command))}")


# -- setup ----------------------------------------------------------------------


def credentials_from_conf():
    """The credentials the YCSB settings (conf/*.properties) use."""
    from bench.ycsb import CONF_DIR, read_properties
    mongo = read_properties(CONF_DIR / "mongodb.properties")["mongodb.url"]
    user, password = re.match(r"mongodb://([^:]+):([^@]+)@", mongo).groups()
    couch = read_properties(CONF_DIR / "couchdb.properties")
    return {"MONGO_INITDB_ROOT_USERNAME": user, "MONGO_INITDB_ROOT_PASSWORD": password,
            "COUCHDB_USER": couch["couchdb.username"], "COUCHDB_PASSWORD": couch["couchdb.password"]}


def ensure_env_file():
    """Creates docker/.env from its example, with the credentials of
    conf/*.properties (they must be the same), if it does not exist."""
    if docker.ENV_FILE.exists():
        return
    lines = []
    values = credentials_from_conf()
    for line in docker.ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        key = line.split("=", 1)[0]
        lines.append(f"{key}={values[key]}" if key in values and not line.startswith("#") else line)
    docker.ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    common.log(f"Created {docker.ENV_FILE} with the credentials of conf/*.properties")


def cmd_setup(args):
    import requests
    common.log("Checking Docker...")
    docker.docker_info()
    docker.run(["docker", "compose", "version"])
    ensure_env_file()
    docker.compose_env.cache_clear()
    common.log(f"Resources: {docker.resources()}")
    common.log("Building the benchmark client image...")
    stream(docker.compose("--profile", "client", "build", "client"))
    common.log("Starting the databases...")
    stream(docker.compose("up", "-d", "--wait", "--wait-timeout", "300", *docker.DATABASES))
    # CouchDB runs as a single node but does not create its system databases.
    env = docker.read_env_file()
    for name in ("_users", "_replicator"):
        status = requests.put(f"http://localhost:5984/{name}", timeout=30,
                              auth=(env["COUCHDB_USER"], env["COUCHDB_PASSWORD"])).status_code
        if status not in (201, 202, 412):
            common.die(f"could not create the CouchDB database {name} (HTTP {status})")
    common.log("Building YCSB (Maven, in the client container)...")
    stream(docker.compose("run", "--rm", "client", "mvn", "-q", "-f", "YCSB-0.17.0/pom.xml",
                          "-Psource-run", "-pl", "site.ycsb:mongodb-binding,site.ycsb:couchdb-binding",
                          "-am", "package", "-DskipTests"))
    common.log("Ready. Next: `uv run bench data`, `uv run bench load`, `uv run bench run test`.")


# -- data and load ---------------------------------------------------------------


def cmd_data(args):
    directory = common.dblp_dir()
    if (directory / common.JSONL_NAME).exists() and not args.force:
        common.log(f"{directory / common.JSONL_NAME} exists (--force converts again)")
        return
    for name in ("dblp.xml", "dblp.dtd"):
        if not (directory / name).exists():
            common.die(f"{directory / name} is missing: download dblp.xml.gz and dblp.dtd from "
                       "https://dblp.org/xml/, uncompress them there (or set DBLP_DIR)")
    preflight(image=True)
    stream(docker.compose("run", "--rm", "client", "python", "dblp/dblp_to_jsonl.py",
                          *(["--force"] if args.force else [])))


def cmd_load(args):
    preflight(image=True)
    config = configs.load("normal")
    if args.sample:
        config["dblp"].update(dataset="sample", sample_size=args.sample)
    config.update(mode="load", source="bench load")
    scale = (args.sample or plan.FULL_DOCUMENTS) / plan.FULL_DOCUMENTS
    items = [plan.Item(f"load/{db}", plan.INGEST[db] * scale) for db in config["run"]["databases"]]
    tasks = [plan.Task("dblp", "Load the DBLP data (only where missing) and verify",
                       "load", {"force": args.force}, items, overhead=plan.LOAD_CHECK)]
    execute(config, tasks, name="load")


# -- run -----------------------------------------------------------------------


def preflight(image=False, config=None):
    """Stops early, with the command to run, if something is missing."""
    docker.docker_info()
    if not docker.ENV_FILE.exists():
        common.die("docker/.env is missing: run `uv run bench setup`")
    if image and docker.run(["docker", "image", "inspect", docker.CLIENT_IMAGE],
                            check=False).returncode != 0:
        common.die(f"the image {docker.CLIENT_IMAGE} is missing: run `uv run bench setup`")
    if config:
        if "ycsb" in config["run"]["parts"] and not all(any(d.glob("*.jar")) for d in YCSB_JARS):
            common.die("YCSB is not built: run `uv run bench setup`")
        if "dblp" in config["run"]["parts"]:
            jsonl, _, _ = dataset(config)
            if not jsonl.exists() and not (common.dblp_dir() / common.JSONL_NAME).exists():
                common.die(f"{jsonl.name} is missing: run `uv run bench data`")


def data_size(config):
    """(documents, parameters already computed) of the DBLP data set of a run."""
    jsonl, _, _ = dataset(config)
    manifest = common.manifest_path(jsonl)
    if config["dblp"]["dataset"] == "sample":
        documents = config["dblp"]["sample_size"]
    elif manifest.exists():
        documents = json.loads(manifest.read_text(encoding="utf-8"))["total"]
    else:
        documents = plan.FULL_DOCUMENTS
    params = jsonl.with_name(jsonl.stem + ".params.json")
    return documents, params.exists()


def show_plan(config, tasks):
    table = Table(title=f"Run '{config['mode']}' ({config['source']})", show_header=False,
                  title_justify="left")
    table.add_column(style="bold")
    table.add_column()
    run, ycsb, dblp = config["run"], config["ycsb"], config["dblp"]
    table.add_row("Databases", ", ".join(run["databases"]) + ("  (one at a time)"))
    if "ycsb" in run["parts"]:
        table.add_row("YCSB", f"{len(ycsb['workloads'])} workloads, {ycsb['records']:,} records, "
                              f"{ycsb['operations']:,} operations, {ycsb['threads']} thread(s), "
                              f"{ycsb['repetitions']} repetition(s), cache {ycsb['cache']}"
                              f" — ~{plan.duration(plan.total(tasks, 'ycsb'))}")
    if "dblp" in run["parts"]:
        documents, _ = data_size(config)
        table.add_row("DBLP", f"{dblp['dataset']} ({documents:,} documents), steps "
                              f"{', '.join(dblp['steps'])}, {dblp['repetitions']} repetitions, "
                              f"scans {dblp['scan_params']} x {dblp['scan_repetitions']}, cold x "
                              f"{dblp['cold_repetitions']} — ~{plan.duration(plan.total(tasks, 'dblp'))}")
    table.add_row("Resources", ", ".join(f"{k}={v}" for k, v in docker.resources().items()))
    table.add_row("Cold start", "page cache emptied too" if run["drop_caches"] else "database restart")
    total = plan.total(tasks)
    end = datetime.datetime.now() + datetime.timedelta(seconds=total)
    table.add_row("Steps", f"{len(tasks)}")
    table.add_row("Estimated", f"~{plan.duration(total)} (ends ~{end:%a %H:%M}); measured on the "
                               "reference machine, corrected live")
    console.print(table)
    from bench.run import measurement_problems
    problems = measurement_problems(common.power_state())
    if problems and config["mode"] != "test":
        console.print(f"[bold]Warning:[/bold] {', '.join(problems)}: the results will say so "
                      "(measurement_conditions in meta.txt). Plug the machine in and choose the "
                      "performance profile for real measurements.")


def execute(config, tasks, name=None):
    tracker = progress.Tracker(tasks, config["mode"], config["source"])
    session = Session(config, tasks, tracker, name=name)
    try:
        session.execute()
    except KeyboardInterrupt:
        tracker.close("interrupted")
        sys.exit(130)
    except SystemExit:
        tracker.close("failed")
        raise
    tracker.close("finished")
    for runner in session.runners.values():
        console.print(f"Results: {runner.dir}" + (f"  (report: {runner.dir / 'report' / 'report.md'})"
                                                   if (runner.dir / "report").exists() else ""))


def cmd_run(args):
    try:
        config = configs.load(args.mode, args.config)
    except configs.ConfigError as e:
        common.die(str(e))
    preflight(image=True, config=config)
    documents, params_cached = data_size(config)
    tasks = plan.build(config, documents, params_cached)
    show_plan(config, tasks)
    if args.plan:
        return
    if not args.yes:
        if not sys.stdin.isatty():
            common.die("not a terminal: add --yes to start without confirmation")
        if input("Start? [y/N] ").strip().lower() not in ("y", "yes", "o", "oui"):
            return
    execute(config, tasks)


# -- the rest ----------------------------------------------------------------------


def latest_runs():
    """The latest run of each part in results/ (development runs excluded)."""
    runs = []
    for part in ("ycsb", "dblp"):
        found = sorted(p for p in (common.ROOT_DIR / "results").glob(f"*_{part}")
                       if (p / "results.csv").exists() and not p.name.startswith("dev-"))
        if found:
            runs.append(found[-1])
    return runs


def cmd_report(args):
    from bench import report
    runs = args.runs or [str(r) for r in latest_runs()]
    if not runs:
        common.die("no run found in results/")
    report.main(runs)


def cmd_status(args):
    print(progress.status())


def cmd_test(args):
    sys.exit(subprocess.run([sys.executable, "-m", "pytest", "-q", *args.pytest],
                            cwd=common.ROOT_DIR).returncode)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="bench", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="check Docker, docker/.env, client image, YCSB, databases")
    data = commands.add_parser("data", help="dblp.xml -> dblp.jsonl")
    data.add_argument("--force", action="store_true", help="convert again")
    load = commands.add_parser("load", help="DBLP data into both databases, if missing")
    load.add_argument("--sample", type=int, nargs="?", const=100_000, metavar="N",
                      help="a random sample of N documents (default 100,000), database dblp_sample")
    load.add_argument("--force", action="store_true", help="empty the target and load it again")
    run = commands.add_parser("run", help="run the benchmark in a mode")
    run.add_argument("mode", choices=configs.MODES)
    run.add_argument("--config", help="custom: the settings file (default: custom.toml)")
    run.add_argument("--yes", action="store_true", help="start without confirmation")
    run.add_argument("--plan", action="store_true", help="show the plan and its duration only")
    commands.add_parser("status", help="progress of the run in progress")
    report = commands.add_parser("report", help="statistics and charts of runs")
    report.add_argument("runs", nargs="*", help="run directories (default: the latest ones)")
    test = commands.add_parser("test", help="unit tests of the code (no database); "
                                            "the benchmark's test mode is `run test`")
    test.add_argument("pytest", nargs="*", help="pytest options")
    args = parser.parse_args(argv)
    {"setup": cmd_setup, "data": cmd_data, "load": cmd_load, "run": cmd_run,
     "status": cmd_status, "report": cmd_report, "test": cmd_test}[args.command](args)


if __name__ == "__main__":
    main()
