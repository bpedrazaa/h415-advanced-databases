"""The command of the benchmark, the same on Linux, Windows and macOS:

    uv run bench setup                 check Docker, create docker/.env, build the client
                                       image and YCSB, start the databases
    uv run bench data                  dblp.xml.gz -> dblp.xml -> dblp.jsonl (in DBLP_DIR, once)
    uv run bench load [--sample [N]]   DBLP data into both databases if missing, verified
    uv run bench run test              every step on reduced data (~15 min): does it work?
    uv run bench run normal            the complete benchmark (~10 h)
    uv run bench run custom [--config FILE]
                                       your settings (custom.toml, see custom.example.toml)
    uv run bench postgres --config FILE --run-dir DIR
                                       the PostgreSQL baseline of one size, into a DBLP run
    uv run bench status                progress of the run in progress (another terminal)
    uv run bench analyze [RUN] [--open]
                                       the report of a run: can it be used, MongoDB vs
                                       CouchDB at a glance, findings, tables, charts,
                                       Excel and CSV export (asks which run if omitted)
    uv run bench test                  unit tests of the code (no database, < 1 s);
                                       not the test mode of the benchmark (`run test`)

`run` shows the plan and its estimated duration, asks for confirmation
(--yes skips it, --plan only shows it), then shows the progress live.
Only Docker and uv are needed on the machine: the databases and the
measurements run in Linux containers.
"""

import argparse
import datetime
import gzip
import json
import re
import secrets
import shutil
import subprocess
import sys

from rich.console import Console
from rich.table import Table

from bench import config as configs
from bench import docker, plan, progress
from bench.run import Session, dataset
from dblp import common

console = Console(highlight=False)
YCSB_JARS = [common.ROOT_DIR / "YCSB-0.17.0" / binding / "target"
             for binding in ("mongodb", "couchdb", "postgrenosql")]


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
            "COUCHDB_USER": couch["couchdb.username"], "COUCHDB_PASSWORD": couch["couchdb.password"],
            # The PostgreSQL baseline is started on demand: its credentials are
            # generated with the others.
            "POSTGRES_USER": "dblp", "POSTGRES_PASSWORD": secrets.token_hex(16)}


def ensure_env_file():
    """Creates docker/.env from its example, with the credentials of
    conf/*.properties (they must be the same), or adds the credentials a
    previous version of the file did not have yet."""
    values = credentials_from_conf()
    if docker.ENV_FILE.exists():
        lines = docker.ENV_FILE.read_text(encoding="utf-8").splitlines()
        present = {line.split("=", 1)[0] for line in lines
                   if "=" in line and not line.startswith("#")}
        missing = [key for key in values if key not in present]
        if missing:
            lines += [f"{key}={values[key]}" for key in missing]
            docker.ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
            common.log(f"Added {', '.join(missing)} to {docker.ENV_FILE}")
        return
    lines = []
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
                          "-Psource-run", "-pl",
                          "site.ycsb:mongodb-binding,site.ycsb:couchdb-binding,site.ycsb:postgrenosql-binding",
                          "-am", "package", "-DskipTests"))
    common.log("Ready. Next: `uv run bench data`, `uv run bench load`, `uv run bench run test`.")


# -- data and load ---------------------------------------------------------------


DBLP_DOWNLOADS = "https://dblp.org/xml/dblp.xml.gz and https://dblp.org/xml/dblp.dtd"


def uncompress(archive, target):
    """archive (gzip) -> target, through target.part; the archive is kept."""
    with open(archive, "rb") as f:
        if f.read(2) != b"\x1f\x8b":
            common.die(f"{archive} is not a gzip archive ({archive.stat().st_size:,} bytes): "
                       "probably the page dblp.org shows to check that the visitor is not a robot. "
                       "Download https://dblp.org/xml/dblp.xml.gz again with a web browser")
    common.log(f"Uncompressing {archive.name} into {target.name} (5.3 GB, a minute or two)...")
    part = target.with_name(target.name + ".part")
    try:
        with gzip.open(archive, "rb") as source, open(part, "wb") as output:
            shutil.copyfileobj(source, output, 1 << 20)
    except (EOFError, OSError) as e:
        part.unlink(missing_ok=True)
        common.die(f"{archive} is damaged or incomplete ({e}): download it again")
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    part.replace(target)


def cmd_data(args):
    directory = common.dblp_dir()
    if (directory / common.JSONL_NAME).exists() and not args.force:
        common.log(f"{directory / common.JSONL_NAME} exists (--force converts again)")
        return
    xml, archive = directory / "dblp.xml", directory / "dblp.xml.gz"
    if not xml.exists() and archive.exists():
        uncompress(archive, xml)
    missing = [name for name in ("dblp.xml", "dblp.dtd") if not (directory / name).exists()]
    if missing:
        common.die(f"{' and '.join(missing)} missing in {directory}: download {DBLP_DOWNLOADS} "
                   "there (README, Getting the DBLP data), or set DBLP_DIR")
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
    databases = list(run["databases"])
    if config.get("include_postgres"):
        databases.append("postgres")
    table.add_row("Databases", ", ".join(databases) + "  (one at a time)")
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
    finally:
        if config.get("include_postgres"):
            docker.run(docker.compose("--profile", "postgres", "stop", "postgres"), check=False)
    tracker.close("finished")
    for runner in session.runners.values():
        console.print(f"Results: {runner.dir}")
    if session.analysis:
        from bench import analyze
        analyze.show(session.analysis, console)


def cmd_run(args):
    try:
        config = configs.load(args.mode, args.config)
    except configs.ConfigError as e:
        common.die(str(e))
    config["include_postgres"] = args.mode == "custom" and not args.without_postgres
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
    if config["include_postgres"] and "ycsb" in config["run"]["parts"]:
        postgres_check = docker.compose("run", "--rm", "-T", "client", "test",
                                        "-r", "/opt/ycsb-postgresql/lib/postgresql.jar")
        if docker.run(postgres_check, check=False).returncode:
            common.log("Building the benchmark client with the PostgreSQL JSONB binding...")
            stream(docker.compose("--profile", "client", "build", "client"))
    execute(config, tasks)


# -- the rest ----------------------------------------------------------------------


def cmd_analyze(args):
    import webbrowser
    from bench import analyze
    runs = analyze.find_runs()
    if not runs:
        common.die("no run in results/: start one with `uv run bench run test`")
    if args.run:
        try:
            run = analyze.select(runs, args.run)
        except analyze.NotFound as e:
            common.die(f"{e} (`uv run bench analyze` lists them)")
    elif sys.stdin.isatty() and len(runs) > 1:
        run = analyze.choose(runs, console)
    else:
        run = runs[0]
    console.print(f"Analysing {run.name}...", style="dim")
    analysis = analyze.write(run)
    analyze.show(analysis, console)
    if args.open:
        webbrowser.open(analysis.html.resolve().as_uri())


def cmd_status(args):
    print(progress.status())


def cmd_test(args):
    sys.exit(subprocess.run([sys.executable, "-m", "pytest", "-q", *args.pytest],
                            cwd=common.ROOT_DIR).returncode)


def cmd_postgres(args):
    from bench import postgres_run
    sys.exit(postgres_run.main(["--config", args.config, "--run-dir", args.run_dir]))


def main(argv=None):
    if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
        # Rich may render Unicode verdict icons to an older Windows code page.
        sys.stdout.reconfigure(errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["custom"]:
        argv.insert(0, "run")
    parser = argparse.ArgumentParser(prog="bench", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="check Docker, docker/.env, client image, YCSB, databases")
    data = commands.add_parser("data", help="dblp.xml.gz -> dblp.xml -> dblp.jsonl")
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
    run.add_argument("--without-postgres", action="store_true",
                     help="custom: run only the selected document databases")
    postgres = commands.add_parser("postgres", help="PostgreSQL baseline of one size, "
                                                    "into a DBLP run directory")
    postgres.add_argument("--config", required=True, help="settings file of the point")
    postgres.add_argument("--run-dir", required=True,
                          help="the _dblp run directory of that point")
    commands.add_parser("status", help="progress of the run in progress")
    analyze = commands.add_parser("analyze", aliases=["report"],
                                  help="the report of a run, with Excel and CSV export")
    analyze.add_argument("run", nargs="?", help="number in the list (1: the latest), name or "
                                                "directory of the run; asked when omitted")
    analyze.add_argument("--open", action="store_true", help="open the report in the browser")
    test = commands.add_parser("test", help="unit tests of the code (no database); "
                                            "the benchmark's test mode is `run test`")
    test.add_argument("pytest", nargs="*", help="pytest options")
    args = parser.parse_args(argv)
    {"setup": cmd_setup, "data": cmd_data, "load": cmd_load, "run": cmd_run,
     "status": cmd_status, "analyze": cmd_analyze, "report": cmd_analyze,
     "test": cmd_test, "postgres": cmd_postgres}[args.command](args)


if __name__ == "__main__":
    main()
