"""Docker and Docker Compose, driven from the host, on Linux, Windows or macOS.

Everything that measures runs in Linux containers (the databases and the
benchmark client); the host only needs Docker and uv. This module builds the
`docker compose` commands with the environment they need:

  * the settings of docker/.env (credentials, and resources if set there);
  * otherwise, resources computed from what Docker sees (`docker info`: the
    machine on Linux, the Docker Desktop virtual machine on Windows/macOS),
    which give, on the reference machine (16 CPUs, 12.7 GB), the values of
    docker/.env.example: databases on CPUs 8-11 with 4 GB, client on 12-15
    with 2 GB;
  * the user owning the files the client writes, the time zone of the host,
    and DBLP_DIR.
"""

import datetime
import json
import os
import subprocess
from functools import lru_cache

from dblp import common

ENV_FILE = common.ROOT_DIR / "docker" / ".env"
ENV_EXAMPLE = common.ROOT_DIR / "docker" / ".env.example"
CONTAINERS = {"mongodb": "benchmark-mongodb", "couchdb": "benchmark-couchdb"}
DATABASES = tuple(CONTAINERS)
CLIENT_IMAGE = "benchmark-client:1"
RESOURCE_KEYS = ("DB_CPUSET", "DB_MEMORY", "MONGO_CACHE_GB", "CLIENT_CPUSET", "CLIENT_MEMORY")


def read_env_file(path=ENV_FILE):
    """KEY=VALUE lines of a .env file (comments and blank lines skipped)."""
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.split(" #", 1)[0].strip().strip("'\"")
    return values


def docker_info():
    """(CPUs, memory in bytes) that Docker gives containers."""
    result = subprocess.run(["docker", "info", "--format", "{{json .}}"], capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        common.die("Docker does not answer: is it installed and running? "
                   f"({result.stderr.strip() or result.stdout.strip()})")
    info = json.loads(result.stdout)
    return info["NCPU"], info["MemTotal"]


def default_resources(cpus, memory_bytes):
    """Same CPU set and memory for the databases (only one runs at a time),
    other CPUs for the client, the first half of the CPUs left to the system.

    The CPU numbers are those Docker sees; give whole physical cores on a
    machine with SMT by setting DB_CPUSET/CLIENT_CPUSET in docker/.env.
    """
    if cpus >= 4:
        half, quarter = cpus // 2, max(1, cpus // 4)
        db = (half, half + quarter - 1)
        client = (half + quarter, min(cpus - 1, half + 2 * quarter - 1))
    else:
        db = client = (0, cpus - 1)  # too few CPUs to separate them
    memory_mib = memory_bytes // 2 ** 20
    db_mib = min(4096, int(memory_mib * 0.33))
    client_mib = min(2048, int(memory_mib * 0.16))
    # MongoDB's own rule for its WiredTiger cache: 50% of (memory - 1 GB).
    cache_gb = max(0.25, round((db_mib / 1024 - 1) / 2, 2))
    span = lambda r: str(r[0]) if r[0] == r[1] else f"{r[0]}-{r[1]}"
    return {"DB_CPUSET": span(db), "DB_MEMORY": f"{db_mib}m", "MONGO_CACHE_GB": f"{cache_gb:g}",
            "CLIENT_CPUSET": span(client), "CLIENT_MEMORY": f"{client_mib}m"}


def posix_tz():
    """The current offset of the host as a POSIX TZ string (e.g. LOCAL-2:00
    for UTC+2), so that the client logs and dates in local time without the
    time zone files of the host."""
    minutes = int(datetime.datetime.now().astimezone().utcoffset().total_seconds() // 60)
    sign = "-" if minutes >= 0 else "+"  # POSIX: positive west of Greenwich
    return f"LOCAL{sign}{abs(minutes) // 60}:{abs(minutes) % 60:02d}"


@lru_cache(maxsize=1)
def compose_env():
    """Environment of every docker compose command: values set in the
    environment or in docker/.env win; the others are computed."""
    configured = {**read_env_file(), **os.environ}
    env = dict(os.environ)
    computed = {}
    if any(key not in configured for key in RESOURCE_KEYS):
        computed.update(default_resources(*docker_info()))
    computed.update({
        "CLIENT_UID": str(os.getuid()) if hasattr(os, "getuid") else "1000",
        "CLIENT_GID": str(os.getgid()) if hasattr(os, "getgid") else "1000",
        "BENCH_TZ": posix_tz(),
        "DBLP_DIR": str(common.dblp_dir()),
    })
    for key, value in computed.items():
        if key not in configured:
            env[key] = value
    return env


def resources():
    """The resources the containers get: environment, then docker/.env, then
    computed defaults."""
    env = compose_env()
    configured = read_env_file()
    return {key: env.get(key, configured.get(key, "?")) for key in RESOURCE_KEYS}


def compose(*args):
    return ["docker", "compose", "-f", str(common.COMPOSE_FILE), *map(str, args)]


def run(command, check=True):
    """Runs a command with the compose environment, output captured."""
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env=compose_env(), cwd=common.ROOT_DIR)
    if check and result.returncode != 0:
        common.die(f"{' '.join(command)} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result


def drop_caches_command():
    """Empties the page cache of the kernel the containers run on (the host
    on Linux, the virtual machine of Docker Desktop elsewhere), from a
    privileged container: no sudo needed."""
    return ["docker", "run", "--rm", "--privileged", "--network", "none", "--entrypoint", "sh",
            CLIENT_IMAGE, "-c", "sync && echo 3 > /proc/sys/vm/drop_caches"]
