"""Shared settings and helpers of the DBLP scripts (part B).

Configuration comes from environment variables, never from files of the
repository:

  DBLP_DIR          directory of dblp.xml, dblp.dtd and of the generated JSON
                    Lines file (default: the parent of the repository root)
  MONGO_INITDB_ROOT_USERNAME, MONGO_INITDB_ROOT_PASSWORD
                    MongoDB credentials (same names as in docker-compose.yml)
  COUCHDB_USER, COUCHDB_PASSWORD
                    CouchDB credentials (same names as in docker-compose.yml)
  COUCHDB_URL       CouchDB server URL (default: http://localhost:5984)
  DOCKER_NETWORK    Docker network of the stack (default: docker_benchmark)
  MONGO_HOST        MongoDB address on that network (default: mongodb:27017)
  MONGO_IMAGE       image providing mongosh/mongoimport (default: mongo:7.0)
  MONGO_TOOLS       "local" to run mongosh/mongoimport/mongoexport directly
                    (benchmark client) instead of in a throwaway container
"""

import datetime
import json
import os
import platform
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
COMPOSE_FILE = ROOT_DIR / "docker" / "docker-compose.yml"
RESULTS_DIR = ROOT_DIR / "results" / "dblp"

JSONL_NAME = "dblp.jsonl"

MONGO_USER_VAR = "MONGO_INITDB_ROOT_USERNAME"
MONGO_PASSWORD_VAR = "MONGO_INITDB_ROOT_PASSWORD"
COUCHDB_USER_VAR = "COUCHDB_USER"
COUCHDB_PASSWORD_VAR = "COUCHDB_PASSWORD"


def log(message):
    print(f"[{datetime.datetime.now():%H:%M:%S}] {message}", file=sys.stderr, flush=True)


def die(message):
    log(f"ERROR: {message}")
    sys.exit(1)


_progress_times = {}


def progress(item, done, total, every=0.5):
    """Reports the progress of an item to the runner (bench/progress.py) when
    it runs this script (BENCH_PROGRESS=1): a marker line on the standard
    output, at most every `every` seconds per item, and always at the end."""
    if os.environ.get("BENCH_PROGRESS") != "1":
        return
    now = time.monotonic()
    if done < total and now - _progress_times.get(item, -every) < every:
        return
    _progress_times[item] = now
    print("@@progress " + json.dumps({"item": item, "done": done, "total": total}), flush=True)


def now_iso():
    """Current local time, in the format of `date -Iseconds`."""
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def dblp_dir():
    """Returns $DBLP_DIR, or the parent of the repository root.

    The default is resolved from the location of this file, not from the
    current directory, so the scripts can be run from anywhere.
    """
    return Path(os.environ.get("DBLP_DIR") or ROOT_DIR.parent).resolve()


def manifest_path(jsonl_path):
    """dblp.jsonl -> dblp.manifest.json (next to the JSON Lines file)."""
    jsonl_path = Path(jsonl_path)
    return jsonl_path.with_name(jsonl_path.stem + ".manifest.json")


def load_manifest(jsonl_path):
    path = manifest_path(jsonl_path)
    if not path.is_file():
        die(f"missing manifest {path}: run dblp/dblp_to_jsonl.py first")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def credentials(user_var, password_var):
    """Returns (user, password) from the environment, or stops with a hint."""
    missing = [var for var in (user_var, password_var) if not os.environ.get(var)]
    if missing:
        die(f"set {' and '.join(missing)} (the credentials declared in docker/docker-compose.yml)")
    return os.environ[user_var], os.environ[password_var]


def couchdb_url():
    return os.environ.get("COUCHDB_URL", "http://localhost:5984").rstrip("/")


class CouchDB:
    """Minimal CouchDB HTTP client: one keep-alive session per thread."""

    def __init__(self):
        self.url = couchdb_url()
        self.auth = credentials(COUCHDB_USER_VAR, COUCHDB_PASSWORD_VAR)
        self._local = threading.local()

    def _session(self):
        session = getattr(self._local, "session", None)
        if session is None:
            session = requests.Session()
            session.auth = self.auth
            self._local.session = session
        return session

    def request(self, method, path, timeout=600, **kwargs):
        try:
            return self._session().request(method, f"{self.url}/{path}", timeout=timeout, **kwargs)
        except requests.ConnectionError:
            die(f"cannot reach CouchDB at {self.url}: start the databases with "
                "`uv run bench setup`, or set COUCHDB_URL")

    def version(self):
        return self.request("GET", "").json().get("version", "unknown")

    @staticmethod
    def db_path(database):
        return quote(database, safe="")


def docker_network():
    return os.environ.get("DOCKER_NETWORK", "docker_benchmark")


def mongo_image():
    return os.environ.get("MONGO_IMAGE", "mongo:7.0")


def local_mongo_tools():
    """True in the benchmark client, which has the MongoDB tools itself
    (MONGO_TOOLS=local): they run directly, not in a throwaway container."""
    return os.environ.get("MONGO_TOOLS") == "local"


def check_docker_network():
    if local_mongo_tools():
        return
    network = docker_network()
    result = subprocess.run(["docker", "network", "inspect", network],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        die(f"Docker network '{network}' not found (see 'docker network ls'); "
            "start the databases with `uv run bench setup`, or set DOCKER_NETWORK")


def image_digest(image):
    result = subprocess.run(["docker", "image", "inspect", image, "--format",
                             "{{index .RepoDigests 0}}"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return result.stdout.strip() or "unknown"


def mongo_tools_origin():
    """Where the MongoDB tools come from, for the metadata."""
    return "local (benchmark client)" if local_mongo_tools() else image_digest(mongo_image())


def tool_dir(host_dir, container_dir):
    """Directory where a MongoDB tool sees host_dir: container_dir, where
    mongo_tool_command mounts it, or host_dir itself with local tools."""
    return str(host_dir) if local_mongo_tools() else container_dir


def mongo_tool_command(tool, args, mounts=()):
    """Command running a MongoDB tool (mongosh, mongoimport, mongoexport)
    against the MongoDB of the stack, authenticated.

    By default the tool runs in a throwaway container of the MongoDB image, on
    the network of the stack; with MONGO_TOOLS=local it runs directly. The
    credentials are expanded by the shell of the tool from the environment
    (passed to docker by name, -e VAR), so their values never appear on the
    docker command line.
    mounts: (host directory, container directory) pairs, mounted read-only
    (ignored with local tools); use tool_dir() for the paths in args.
    """
    credentials(MONGO_USER_VAR, MONGO_PASSWORD_VAR)
    script = (f'exec {tool} --host "${{MONGO_HOST:-mongodb:27017}}" '
              f'--username "${MONGO_USER_VAR}" --password "${MONGO_PASSWORD_VAR}" '
              f'--authenticationDatabase admin "$@"')
    shell = ["sh", "-c", script, tool, *args]
    if local_mongo_tools():
        return shell
    command = ["docker", "run", "--rm", "--network", docker_network(),
               "-e", MONGO_USER_VAR, "-e", MONGO_PASSWORD_VAR,
               "-e", f"MONGO_HOST={os.environ.get('MONGO_HOST', 'mongodb:27017')}"]
    for source, target in mounts:
        command += ["-v", f"{source}:{target}:ro"]
    return command + [mongo_image(), *shell]


def mongosh_json(script):
    """Runs a mongosh script that prints one JSON value, and returns it.

    Scripts print with EJSON.stringify (relaxed Extended JSON): JSON.stringify
    would print 64-bit integers (sizes above 4 GB) as {high, low} objects.
    """
    result = subprocess.run(mongo_tool_command("mongosh", ["--quiet", "--eval", script]),
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        die(f"mongosh failed: {result.stderr.strip() or result.stdout.strip()}")
    return json.loads(result.stdout.strip().splitlines()[-1])


def mongoexport_documents(database, collection, query):
    """Returns the documents matching a query, as relaxed Extended JSON
    (int32 values come back as plain JSON integers)."""
    with tempfile.TemporaryDirectory() as directory:
        Path(directory, "query.json").write_text(json.dumps(query), encoding="utf-8")
        result = subprocess.run(
            mongo_tool_command("mongoexport",
                               ["--quiet", "--db", database, "--collection", collection,
                                "--queryFile", f"{tool_dir(directory, '/query')}/query.json",
                                "--jsonFormat", "relaxed"],
                               mounts=[(directory, "/query")]),
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        die(f"mongoexport failed: {result.stderr.strip()}")
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


# Windows power schemes (powercfg), by GUID: their names are translated.
WINDOWS_SCHEMES = {
    "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c": "performance",       # High performance
    "e9a42b02-d5df-448d-aa00-03f14749eb61": "performance",       # Ultimate Performance
    "381b4222-f694-41f0-9685-ff5bb260df2e": "balanced",
    "a1841308-3541-4fab-bc81-f71556f20b4a": "power-saver",
}


def windows_profile(powercfg_output):
    """Profile of the active Windows power scheme, from `powercfg /getactivescheme`."""
    text = powercfg_output.lower()
    return next((name for guid, name in WINDOWS_SCHEMES.items() if guid in text), "unknown")


def _command(*args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout if result.returncode == 0 else ""


def power_state():
    """AC adapter and power profile of the machine (Linux, Windows, macOS;
    "unknown" for what cannot be read), plus the CPU frequency policy on Linux.

    power_profile is "performance" when the machine is set for performance
    (Linux platform profile, Windows high/ultimate performance scheme).
    """
    state = {"power_ac": "unknown", "power_profile": "unknown",
             "cpu_governor": "unknown", "cpu_epp": "unknown"}
    system = platform.system()
    if system == "Linux":
        for supply in Path("/sys/class/power_supply").glob("*"):
            if _read(supply / "type") == "Mains":
                state["power_ac"] = "yes" if _read(supply / "online") == "1" else "no"
        cpufreq = Path("/sys/devices/system/cpu/cpu0/cpufreq")
        state.update(power_profile=_read("/sys/firmware/acpi/platform_profile"),
                     cpu_governor=_read(cpufreq / "scaling_governor"),
                     cpu_epp=_read(cpufreq / "energy_performance_preference"))
    elif system == "Windows":
        import ctypes

        class SystemPowerStatus(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("Reserved", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
        status = SystemPowerStatus()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            state["power_ac"] = {0: "no", 1: "yes"}.get(status.ACLineStatus, "unknown")
        state["power_profile"] = windows_profile(_command("powercfg", "/getactivescheme"))
    elif system == "Darwin":
        battery = _command("pmset", "-g", "batt")
        if battery:
            state["power_ac"] = "yes" if "AC Power" in battery else "no"
        if "lowpowermode         1" in _command("pmset", "-g"):
            state["power_profile"] = "low-power"
    return state


def git_state():
    def git(*args):
        try:
            result = subprocess.run(["git", "-C", str(ROOT_DIR), *args],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace")
        except FileNotFoundError:  # git not installed
            return None
        return result.stdout.strip() if result.returncode == 0 else None
    commit = git("rev-parse", "--short", "HEAD") or "unknown"
    # results/ holds the output of the run itself: it is not a change to the code.
    status = git("status", "--porcelain", "--", ".", ":(exclude)results")
    return {"git_commit": commit,
            "git_dirty": "unknown" if status is None else ("yes" if status else "no")}


def cpu_model():
    system = platform.system()
    if system == "Linux":
        try:
            with open("/proc/cpuinfo", encoding="utf-8") as f:
                return next((line.split(":", 1)[1].strip() for line in f
                             if line.startswith("model name")), "unknown")
        except OSError:
            return "unknown"
    if system == "Windows":
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                 r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            return platform.processor() or "unknown"
    if system == "Darwin":
        return _command("sysctl", "-n", "machdep.cpu.brand_string").strip() or "unknown"
    return platform.processor() or "unknown"


def host_info():
    return {
        "python_version": platform.python_version(),
        "kernel": f"{platform.system()} {platform.release()}",
        "cpu": cpu_model(),
        "cpu_count": os.cpu_count(),
        # What this process may use: a container sees its cpuset and memory limit.
        "cpus_available": (len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity")
                           else os.cpu_count()),
        "memory_limit": cgroup_memory_limit(),
    }


def cgroup_memory_limit():
    """memory.max of the cgroup (v2) of this process: bytes, "max" or "unknown"."""
    try:
        with open("/proc/self/cgroup", encoding="utf-8") as f:
            path = next(line.split(":", 2)[2].strip() for line in f if line.startswith("0::"))
    except (OSError, StopIteration):
        return "unknown"
    return _read(Path("/sys/fs/cgroup") / path.lstrip("/") / "memory.max")


def new_results_dir(name, path=None):
    """Creates path, by default results/dblp/<date>_<name>/, and returns it."""
    path = Path(path) if path else RESULTS_DIR / f"{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}_{name}"
    path.mkdir(parents=True)
    return path


def write_meta(path, items):
    """Writes meta.txt, one key=value line per item."""
    with open(path, "w", encoding="utf-8") as f:
        for key, value in items.items():
            f.write(f"{key}={value}\n")


def common_meta():
    """Metadata recorded with every DBLP result, after the specific keys."""
    return {**git_state(), **host_info(), **power_state(),
            "official": "no (the machine is not configured for benchmarks yet)"}


def write_json(path, value):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(value, f, indent=2, ensure_ascii=False)
        f.write("\n")
