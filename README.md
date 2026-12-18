# YCSB Document Database Benchmark

Benchmark of **MongoDB**, **CouchDB** and **PostgreSQL 17**, in two parts:

* **Part A — YCSB**: synthetic key-value workloads, with a customized
  **YCSB 0.17.0** (the core and the MongoDB, CouchDB and PostgreNoSQL
  bindings). PostgreSQL stores each record in a JSONB column.
* **Part B — DBLP**: the publications of the DBLP bibliography, loaded
  into MongoDB and CouchDB, with a PostgreSQL baseline over the same
  documents (see [Part B — DBLP](#part-b--dblp)).

---

# Project layout

```text
advanced-databases/
├── docker/
│   ├── docker-compose.yml      # the databases and the benchmark client
│   ├── .env.example            # settings (credentials, CPUs, memory): copy to .env
│   ├── couchdb.ini             # CouchDB settings (shards, no automatic compaction)
│   └── client/Dockerfile       # image of the benchmark client
├── conf/                       # YCSB MongoDB and CouchDB settings (PostgreSQL uses docker/.env)
│   ├── mongodb.properties
│   └── couchdb.properties
├── analysis/
│   └── results.py              # reading/checking of the YCSB JSON exports
├── results/                    # one directory per run and its report (uv run bench run|analyze)
│   └── dblp/                   # one directory per DBLP pipeline step (load, verify)
├── pyproject.toml, uv.lock     # Python project (uv): dependencies pinned, the command `bench`
├── bench/                      # the command and the runner, for both parts
│   ├── cli.py                  # uv run bench setup|data|load|run|status|analyze|test
│   ├── presets/                # the test and normal modes (TOML)
│   ├── config.py, plan.py      # settings of a run, its steps and their estimated duration
│   ├── progress.py, run.py     # live progress; execution (one database at a time)
│   ├── docker.py               # docker compose, resources computed from what Docker sees
│   ├── ycsb.py, dblp_*.py      # the measurements (run in the client container)
│   ├── report.py               # statistics, tables and charts
│   ├── analyze.py              # the report of a run, Excel and CSV export
│   └── tests/
├── custom.example.toml         # template of the custom mode (copy to custom.toml)
├── Makefile                    # optional shortcuts for `uv run bench ...`
├── dblp/                       # part B: DBLP conversion, sampling, loading and verification
│   └── tests/
└── YCSB-0.17.0/                # YCSB core + the mongodb, couchdb and postgrenosql bindings
```

The three concerns are kept apart: **where** to run (`conf/`), **what** to run
(the workload files) and **how** to run it (`bench/`). YCSB accepts several
`-P` files, so a workload and a connection file are simply combined.

---

# Requirements

On **Linux, Windows or macOS**, only:

* **Docker** with Compose v2 (`docker compose`): Docker Engine on Linux,
  Docker Desktop (WSL 2 backend) on Windows and macOS. The databases and
  the benchmark client (Java, Maven, Python and the MongoDB tools) are
  containers.
* **uv** (<https://docs.astral.sh/uv/>): it installs Python 3.12 and the
  pinned packages of `uv.lock`, and runs the command `bench`.
  Linux/macOS: `curl -LsSf https://astral.sh/uv/install.sh | sh`;
  Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
* About 40 GB of free disk for part B (see [Reproducing](#reproducing-the-benchmark)).

---

# Quick start

Download the DBLP data first: [`dblp.xml.gz`](https://dblp.org/xml/dblp.xml.gz)
(1.1 GB) and [`dblp.dtd`](https://dblp.org/xml/dblp.dtd), into the parent
directory of the repository ([Getting the DBLP data](#getting-the-dblp-data)).
Then, the same commands on Linux, Windows (PowerShell) and macOS:

```bash
uv run bench setup        # Docker checked, docker/.env, client image, YCSB built, databases up
uv run bench data         # DBLP: dblp.xml.gz -> dblp.jsonl (once, ~10 min)
uv run bench load         # DBLP data into both databases if missing, verified (~40 min once)
uv run bench run test     # the benchmark on reduced data (~10 min): does everything work?
uv run bench run normal   # the complete benchmark (~9-10 h, see Modes)
uv run bench analyze      # the report of a run: verdict, MongoDB vs CouchDB, Excel/CSV
```

`uv run bench run` shows the plan and its estimated duration before it
starts, then the progress live (`uv run bench status` from another
terminal). See [Modes and progress](#modes-and-progress), then
[Analysing the results](#analysing-the-results).

Not to be confused: `uv run bench test` runs the **unit tests** of the code
(less than a second, no Docker, no database), `uv run bench run test` the
**test mode of the benchmark** (the real chain on reduced data).

The full procedure, with the conditions of a measurement, is in
[Reproducing the benchmark](#reproducing-the-benchmark).

---

# Reproducing the benchmark

From a fresh clone, on Linux, Windows or macOS (the commands are the same;
on Windows, run them in PowerShell or Windows Terminal):

1. **Requirements**: Docker (Compose v2) and uv, see
   [Requirements](#requirements). About 40 GB of free disk (DBLP XML and
   JSON Lines 9 GB, MongoDB 3 GB, CouchDB 8 GB of data and up to 16 GB of
   indexes before compaction). On Windows and macOS, give Docker Desktop
   enough of the machine (Settings → Resources; 8 CPUs and 12 GB as on the
   reference machine, or less: the resources of the containers adapt), and
   prefer a clone inside WSL (`\\wsl$\...`): files read from a Windows drive
   are slower in the containers.
2. **Data**: download <https://dblp.org/xml/dblp.xml.gz> (1.1 GB) and
   <https://dblp.org/xml/dblp.dtd> into the parent directory of the
   repository; nothing else, `uv run bench data` uncompresses the archive.
   Details: [Getting the DBLP data](#getting-the-dblp-data).
3. **Setup and data** (about an hour, once):

   ```bash
   uv run bench setup     # creates docker/.env (credentials of conf/*.properties) if missing,
                          # builds the client image and YCSB, starts the databases
   uv run bench data      # dblp.xml.gz -> dblp.xml -> dblp.jsonl (~10 min)
   uv run bench load      # both databases (~30 min) and verification (~10 min)
   uv run bench run test  # the whole chain on reduced data (~10-15 min)
   ```

4. **Conditions of a measurement**: AC power, the performance power profile
   (Linux: `powerprofilesctl set performance`; Windows: the *High
   performance* plan), other applications closed. The runner reads the power
   state, warns before starting, and writes it in `meta.txt`
   (`measurement_conditions=ok`, or what is wrong).
5. **Measurements** (hours: run them overnight):

   ```bash
   uv run bench run normal     # ~9-10 h: YCSB ~3 h, DBLP ~6-7 h
   uv run bench run custom     # or your own settings (custom.toml)
   uv run bench analyze        # the report of a run (also written at the end of a run)
   ```

   With the normal settings, part B spends most of its time in CouchDB:
   scans without index (~4.5 min each) and view builds (~1.5 h).
6. **Results**: commit `results/<date>_ycsb/`, `results/<date>_dblp/` and
   `results/<date>_report/`, then analyse them: see
   [Analysing the results](#analysing-the-results).

---

# Analysing the results

One command, after a run:

```bash
uv run bench analyze          # lists the runs and asks which one (Enter: the latest)
uv run bench analyze 1        # the latest run directly (2: the one before, or its name)
uv run bench analyze --open   # the same, and opens the report in the browser
```

It prints the essentials in the terminal and writes the report of the run
into **`results/<date>_report/`** (`results/dev-<date>_report/` for the
test mode). `uv run bench run` already writes it at the end of each part
and prints the same summary; `analyze` writes it again (`report` is another
name for it).

| File | Open it with | For |
|---|---|---|
| **`report.html`** | any browser (one file, charts included) | **reading the results**: everything below |
| `report.md` | a Markdown viewer, GitHub | the same, to copy into the written report |
| `charts/*.png` | — | the charts, MongoDB in blue, CouchDB in orange |
| `<date>.xlsx` | Excel, LibreOffice, Google Sheets | your own tables and charts ([below](#deeper-analyses)) |
| `data/*.csv` | pandas, R | your own analyses ([below](#deeper-analyses)) |

## What the report says

In this order:

1. **Usable for the report: yes / yes, with reservations / no**, and why.
   *No*: test mode (its numbers mean nothing), the machine was not in
   measurement conditions (battery, power profile other than performance),
   the run is incomplete. *Reservations*: uncommitted code (the code
   measured cannot be found again), fewer than 3 repetitions, DBLP on a
   sample, failed YCSB operations (to mention).
2. **At a glance**: MongoDB against CouchDB, one row per comparison: the
   median of each, which one is better and by how much, and whether that
   difference is **consistent**.
3. **Findings**: the same in sentences, ready to reuse.
4. Every table and chart in detail, the conditions of the run (its
   `meta.txt`), how to read the report, and the files.

For instance, in the terminal (a test run: the numbers mean nothing):

```text
✗ Usable for the report: no
  - test mode: reduced data and a single repetition. It only checks that everything works; its numbers mean nothing
  - the machine was not in measurement conditions (power profile low-power): plug it in and choose the performance profile

At a glance (medians)
Compared            ┃           MongoDB ┃            CouchDB ┃ Better       ┃ Consistency
━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━
DBLP, indexes       │                   │                    │              │
  point_read        │  304 µs (primary) │   1.7 ms (primary) │ MongoDB 5.5× │ clear (100/100)
  year_type_filter  │    2.3 ms (index) │    32.9 ms (mango) │ MongoDB 14×  │ clear (20/20)
  per_year          │   62.7 ms (index) │     15.3 ms (view) │ CouchDB 4.1× │ 1 measurement
...
Findings
  - DBLP queries with indexes: MongoDB is faster on 6 of 7 queries (2.2× to 14×); CouchDB is faster on per_year (4.1×).
  - Build every secondary index (one after the other): MongoDB 0.7 s, CouchDB 55.2 s (MongoDB, 75× faster).
...
Full report  results/dev-2026-10-02_13-37-47_report/report.html  (open it in a browser, or: uv run bench analyze --open)
```

## How the comparison is made

These choices shape what the table at a glance says; they are in
`bench/analyze.py`:

* **Each database at its best.** For a DBLP query, the fastest of the
  variants it was measured with (shown in brackets): `index` (MongoDB
  secondary indexes), `mango` (CouchDB Mango with a JSON index), `view`
  (CouchDB MapReduce view), `primary` (the `_id` index). The variants
  without secondary indexes (`noindex`, full scans) are compared in a group
  of their own: they show what an index brings more than they compare the
  databases. CouchDB cannot aggregate without a view: `per_year`,
  `top_venues` and `top_authors` have no row there.
* **Medians**, of every execution (DBLP: all parameters and repetitions;
  YCSB: the repetitions). "Better": the larger median divided by the
  smaller one; below 5% the two are *about equal*.
* **Consistency**: is the better database better measurement by
  measurement, not only on the median? A query run with many parameters
  (100 keys, 20 authors...) is compared parameter by parameter, each by its
  median over the repetitions: `20/20` means the same database won for
  each. Otherwise (YCSB, aggregations, writes) the repetitions are compared:
  *clear* when every measurement of one database beats every measurement of
  the other (the ranges are apart). *mostly*: at least 80% of the
  parameters; *uncertain*: less, or overlapping ranges: no conclusion;
  *1 measurement*: nothing to compare.
* **What the indexes cost** sits next to the queries: the time to build
  them all (one after the other), the disk with and without them, and the
  writes with them. For CouchDB a write includes the refresh of its views
  (it updates them when they are next read, MongoDB its indexes during the
  write).
* YCSB loads: every load of the run counts (each workload starts from a
  freshly loaded database; the loads are the same operation).

## Interpret

1. **Use only the runs whose verdict is not *no*,** and compare numbers of
   the same run only (same machine, same settings).
2. **Compare like with like**: a query with an index on both sides. The
   `noindex` variants show what an index brings.
3. **Put each query time next to the cost of its index**: CouchDB answers
   the aggregations from views it keeps up to date, which it paid for with
   long builds and disk space; MongoDB computes them at every query.
4. **A difference that is not consistent (*uncertain*) is not a
   difference**: say so, or run more repetitions.
5. **Say what was not measured**: one client thread, one machine, one node
   (see [Limitations](#limitations)).

## Deeper analyses

The exports hold every measured value, not only the tables of the report.

**Excel, LibreOffice, Google Sheets**: `<date>.xlsx`, one sheet each:

| Sheet | Content |
|---|---|
| Read me | the verdict, the findings, what each sheet holds |
| At a glance | the comparisons, with numbers (medians, ratio, consistency) |
| Statistics | every group of measurements: n, median, p95, min, max, mean, sd |
| Measurements | every measured value, one per row |
| Conditions | settings, machine and versions of the run |

Every sheet has filters on its header row; numbers are numbers. For a
table of your own, insert a pivot table on *Statistics* or *Measurements*
(rows: `workload`, columns: `database`, values: `median` or `value`,
filters: `metric`, `cache`, `variant`).

**pandas** (without installing it in the project) or **R**: `data/` holds
the same as CSV: `measurements.csv` (every value), `summary.csv`,
`comparison.csv`, `conditions.csv`.

```bash
# DBLP: median latency (ms) of each query and variant, both databases side by side
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/<date>_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'variant', 'database'])['value'].median().unstack('database').round(2))
"

# Several runs together (another machine of the group, another setting...):
# measurements.csv has run_name and mode on every row
uv run --with pandas python -c "
import glob, pandas as pd
df = pd.concat(pd.read_csv(p) for p in glob.glob('results/*_report/data/measurements.csv'))
t = df[(df.phase == 'run') & (df.operation == 'OVERALL') & (df.metric == 'throughput_ops_s')]
print(t.groupby(['run_name', 'workload', 'database'])['value'].median().unstack('database').round(0))
"
```

```r
df <- read.csv("results/<date>_report/data/measurements.csv")
```

Columns of `measurements.csv`: `run_name` and `mode` (of the whole run),
then those of `results.csv` ([Runner](#runner)): `run`, `part`,
`database`, `workload`, `variant`, `phase`, `operation`, `cache`,
`repetition`, `sample`, `metric`, `value`, `unit`. In a pivot by database,
an empty cell (`NaN`) is a variant the database does not have (`view` is
CouchDB's, `index` MongoDB's).

The run directories keep the raw material: `results/<date>_<part>/run.log`
(the whole output; `WARNING` lines), `plans-<database>.json` (the index each
DBLP query used: `IXSCAN(author_1)`, `mango index type_year`, `view`, or
`COLLSCAN`, `_all_docs` when it read everything), `ycsb/` (the YCSB
exports).

---

# Configuration

| What | Where |
|---|---|
| Server credentials, CPU sets, memory limits | `docker/.env` (from `docker/.env.example`, ignored by git) |
| Versions, ports, database settings | `docker/docker-compose.yml`, `docker/couchdb.ini` (see [Infrastructure](#infrastructure)) |
| Client connection (URL, credentials, database) | `conf/mongodb.properties`, `conf/couchdb.properties` |
| Size of the benchmark | the modes: `bench/presets/*.toml`, `custom.toml` (see [Modes and progress](#modes-and-progress)) |
| Operation mix | workload files |

The credentials of `docker/.env` must be those of `conf/*.properties`. MongoDB
only reads them when its volume is created: to change them afterwards, change
the user in MongoDB, or recreate the volume (`docker compose down -v` in
`docker/` **deletes the data**; `uv run bench setup` starts the stack again).

`uv run bench setup` creates `docker/.env` from `docker/.env.example` with the
credentials of `conf/*.properties` when it does not exist.

MongoDB is pinned to 7.0: MongoDB 8.x refuses to start on Linux kernels 6.19
and newer ([SERVER-121912](https://jira.mongodb.org/browse/SERVER-121912)).

---

# Infrastructure

The stack is set up so that both databases are measured with the same
resources, one at a time, and without anything running behind the
measurements. Every setting below is in `docker/docker-compose.yml`,
`docker/couchdb.ini` or `docker/.env`.

| Setting | Value | Why |
|---|---|---|
| Images | `mongo:7.0.43` and `couchdb:3.5.2`, pinned by digest | a tag like `7.0` moves with each patch release; the digest fixes the exact image |
| CPUs | each database: `cpuset` 8-11 (cores 4-5: 2 cores, 4 threads); client: 12-15 (cores 6-7); the rest of the machine keeps 0-7 | with a cpuset (not a CPU quota) each server sees exactly its CPUs: MongoDB reports 4 cores and the Erlang VM of CouchDB runs 4 schedulers, where with a quota they would size themselves for 16 CPUs and be throttled |
| Memory | each database 4 GB, client 2 GB, no swap (`memswap_limit` = `mem_limit`) | the same budget for both databases; the page cache of their files is counted in it |
| MongoDB cache | WiredTiger 1.5 GB (`--wiredTigerCacheSizeGB`) | what MongoDB chooses itself in a 4 GB container (50% of memory − 1 GB), made explicit |
| CouchDB | `n=1`, `q=2`; automatic compaction and index cleanup off | one copy per document on a single node; two shards per database (the default, one per physical core); compactions are triggered explicitly (before measuring disk usage) instead of at unpredictable times: the compaction daemon still queues jobs, visible in `/_node/_local/_smoosh/status`, but never starts them |
| One database at a time | `uv run bench` starts only the measured one | both databases have the same CPUs |
| Ports | published on `127.0.0.1` only | they were published on every interface, with the default credentials |
| Credentials | `docker/.env` | no credentials in the compose file |
| Shutdown | `stop_grace_period: 1m` | clean shutdowns when a container is restarted for a cold-cache measurement |

When they are not set in `docker/.env`, `uv run bench` computes the CPU
sets and memory limits from what Docker sees (`docker info`: the machine on
Linux, the Docker Desktop virtual machine elsewhere), `bench/docker.py`:
the databases on the third quarter of the CPUs with 33% of the memory (at
most 4 GB), the client on the last quarter with 16% (at most 2 GB), the
first half left to the system; on the reference machine (16 CPUs, 12.7 GB)
this gives exactly the values above. To give each container whole physical
cores on a machine with SMT, set them in `docker/.env` (`lscpu -e=CPU,CORE`
lists the threads of each core on Linux).

**CouchDB settings.** `couchdb.ini` is mounted outside `/opt/couchdb` and
copied into `etc/local.d` by the `entrypoint` of the service: the entrypoint of
the image takes ownership of every file under `/opt/couchdb`, and exits at
once (code 1, no log) on a file mounted read-only there.

## Benchmark client

The clients run in a container of their own, `client`, next to the databases
on the Docker network (no `docker-proxy` between them), with their own CPUs
and memory:

```bash
docker compose -f docker/docker-compose.yml build client       # once
docker compose -f docker/docker-compose.yml run --rm client <command>
```

| | |
|---|---|
| Image | `benchmark-client:1`: Ubuntu 24.04, OpenJDK 21.0.12.1 and Maven 3.8.7 (YCSB is built in it by `bench setup`), Python 3.12 with the packages of `uv.lock`, git, and `mongosh`, `mongoimport`, `mongoexport` copied from the pinned `mongo` image |
| Files | the repository at `/bench` (working directory), `DBLP_DIR` at `/dblp`, a volume for the Maven cache |
| User | uid 1000 (`CLIENT_UID`), so that the files it writes belong to the host user |
| Environment | the credentials of `docker/.env`; `COUCHDB_URL=http://couchdb:5984`, `MONGO_HOST=mongodb:27017`, `MONGO_TOOLS=local` (the MongoDB tools of the image, not `docker run`); `TZ`, the offset of the host (set by `bench`) |

The profile `client` keeps it out of `docker compose up`. For example:

```bash
docker compose -f docker/docker-compose.yml run --rm client pytest dblp/tests
docker compose -f docker/docker-compose.yml run --rm client python dblp/verify_load.py
```

YCSB runs in it as well, with the host names of the network instead of
`localhost`: the [runner](#runner) does it for part A.

**Power.** Before measuring: AC power and `powerprofilesctl set performance`.
The state is recorded in every `meta.txt` of part B (`power_ac`,
`power_profile`, `cpu_governor`, `cpu_epp`), but not controlled. In the client
the platform profile reads `unknown` (Docker hides `/sys/firmware`).

**Checked after the change** (2026-09-27): limits applied (`docker inspect`);
MongoDB sees 4 cores, a 4096 MB limit and a 1.5 GB cache; only 4 Erlang
schedulers of CouchDB did any work; new CouchDB databases get `n=1, q=2`; the
compaction daemon queued 4 jobs and started none; data intact; YCSB on the
host and in the client, and `verify_load.py` in the client, all succeed.

---

# Runner

`uv run bench` runs a whole benchmark with one command, for both parts,
with the same infrastructure, resources and metadata, on Linux, Windows or
macOS (`bench/cli.py`; `make` only offers shortcuts to it):

```bash
uv run bench setup                    # once (and after a change of uv.lock or of the client)
uv run bench load [--sample [N]]      # DBLP data in both databases, if missing
uv run bench run test|normal|custom   # see Modes and progress
uv run bench status                   # progress of the run in progress
uv run bench analyze [RUN] [--open]   # the report of a run (see Analysing the results)
uv run bench test                     # unit tests
```

`bench load` loads the DBLP data into a database only if it does not hold
it yet, then verifies both loads; it refuses to replace a target that holds
other documents without `--force` (a sample target is simply replaced).
`bench run` loads what is missing the same way before measuring.

It runs on the host, from the root of the repository, and drives the
infrastructure with `docker compose` (`bench/run.py`, `bench/docker.py`):
only the measured database runs, it is restarted before the cold series,
and the metadata of the machine and of the containers are recorded. The
measurements run in the [benchmark client](#benchmark-client)
(`docker compose run --rm client python -m bench.ycsb|bench.dblp_workload ...`).
Both databases always get the same parameters.

Each run writes `results/<date>_<part>/`, and its report
`results/<date>_report/` ([Analysing the results](#analysing-the-results)):

| File | Content |
|---|---|
| `meta.txt` | date, parameters, git commit, machine, **power state** and `measurement_conditions` (`ok`, or what is wrong: not on AC power, profile other than `performance`), images, CPU sets and memory of the containers, Java of the client; `key=value` lines |
| `results.csv` | every measured value, in the format common to both parts (below) |
| `run.log` | the output of the run |
| `ycsb/` | part A: YCSB exports and logs, `ycsb/<workload>/<database>/<phase>-<rep>.json` and `.log`; cold-cache exports are `load-cold-<rep>`, `run-cold-<rep>` |
| `params.json`, `plans-<database>.json`, `ingest-<database>/` | part B: query parameters and expected results, query plans, loads |

Format of `results.csv` (`bench/output.py`), one row per value:

| Column | Part A (YCSB) | Part B (DBLP) |
|---|---|---|
| `run`, `part`, `database` | run directory, `ycsb`, `mongodb`/`couchdb` | same, `dblp` |
| `workload` | `workloada`... | query (`author_search`...), index (`author`...), `writes`, `ingest` |
| `variant` | — | `primary`, `noindex`, `index` (MongoDB), `mango`, `view` (CouchDB) |
| `phase` | `load`, `run` | `query`, `index_build`, `compaction`, `disk`, `write`, `index_refresh`, `ingest` |
| `operation` | `OVERALL`, `READ`, `UPDATE`, `INSERT`, `SCAN`, `READ-MODIFY-WRITE` | writes: `insert`, `update`, `delete`; index builds and sizes: the index or the data |
| `cache` | `warm`, `cold` | queries: `warm`, `cold`; empty for the other phases |
| `repetition`, `sample` | repetition, — | repetition, index of the query parameter |
| `metric`, `value`, `unit` | `throughput_ops_s`, `runtime_ms`, `operations`, `latency_avg_us`, `latency_min_us`, `latency_max_us`, `latency_p95_us`, `latency_p99_us`, `ok`, `failed` | `latency_ms` and `results` (each execution), `duration_s` and `size_bytes` (index builds), `duration_s` (compactions), `file_bytes` and `logical_bytes` (disk), `latency_ms` (write batches) |

Part A rows are the summaries YCSB computes for each run; part B rows are
single executions, so that medians and percentiles are computed afterwards.

## Part A in the runner

Part A runs YCSB with its bindings, settings (`conf/*.properties`) and
measurements unchanged: for each repetition, each database and each
workload, the database is emptied, loaded (every insert must succeed) and
benchmarked; failed operations are reported, not fatal. The order of the
databases alternates between repetitions. YCSB runs in the client (it
reaches the databases by their names on the Docker network, through a
properties file that only replaces the host names), only the measured
database runs, and the measurements go to `results.csv`. Custom workloads
go in a `workloads/` directory at the root of the project; they take
precedence over the YCSB ones with the same name.

Settings (`[ycsb]` of a mode, see [Modes and progress](#modes-and-progress)):

| Setting | Normal | Test |
|---|---|---|
| `[run] databases` | `mongodb`, `couchdb` | same |
| `workloads` | `workloada` to `workloadf` | same |
| `records`, `operations`, `threads` | 100,000, 100,000, 1 | 1,000, 1,000, 1 |
| `repetitions` | 3 (each is a load and a run of every workload: about 5 minutes per CouchDB load) | 1 |
| `cache` | `warm` (run right after the load); `cold` (the database is restarted between load and run); `both` (see [Cold and warm cache](#cold-and-warm-cache)) | `warm` |
| `[run] drop_caches` | `false`: with `cold`, `true` also empties the page cache | same |

## Part B in the runner: queries, indexes, writes

Part B loads the data if missing, computes the query parameters, then, for each database
(alone): `prepare` (removes what a stopped run may have left, drops the
secondary indexes, checks the number of documents, compacts and measures
the disk), `noindex` (queries, then writes, without secondary index),
`build` (each index built and timed alone, then compaction and disk again),
`index` (queries and writes with the indexes), `cold` (each query of the
index state right after a restart of the database).

### Queries

Every query has the same meaning, and returns the same result, in both
databases (`bench/dblp_queries.py`):

| Query | Result | MongoDB | CouchDB |
|---|---|---|---|
| `point_read` | the document with a given `_id` | `find_one({_id})` | `GET /dblp/{id}` |
| `author_search` | the publications of an author (full documents) | `find({author: a})` | Mango `{author: {$elemMatch: {$eq: a}}}`; view `by_author`, `key=a`, `include_docs` |
| `year_type_filter` | the publications of a type from year y1 to y2 (full documents) | `find({type, year: {$gte, $lte}})` | Mango `{type, year: {$gte, $lte}}`; view `by_type_year`, `startkey`/`endkey` |
| `per_year` | number of publications per year | `$group` by year | view `by_year`, `_count`, `group=true` |
| `top_venues` | the 20 venues (journal, else booktitle) with most publications | `$group` + `$sort` + `$limit` | view `by_venue`, `_count`, `group=true`, top 20 kept by the client |
| `top_authors` | the 20 authors with most publications | `$unwind` + `$group` + `$sort` + `$limit` | view `by_author`, `_count`, `group=true`, top 20 kept by the client |
| `coauthors` | co-authors of an author, with their number of joint publications | aggregation (`$match`, `$unwind`, `$group`) | the author's publications (Mango or view), counted by the client |

An author listed twice in a publication counts once everywhere; top lists
are sorted by count, then by name, so ties are resolved identically.

Variants measured (`primary`: the `_id` index, measured once, without
secondary indexes):

| Query | MongoDB `noindex` | MongoDB `index` | CouchDB `noindex` (Mango scan) | CouchDB `mango` | CouchDB `view` |
|---|:-:|:-:|:-:|:-:|:-:|
| `author_search`, `coauthors` | ✓ | ✓ | ✓ | — (1) | ✓ |
| `year_type_filter` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `per_year`, `top_venues`, `top_authors` | ✓ | ✓ | — (2) | — (2) | ✓ |

(1) A Mango JSON index indexes the whole value of a field, not the elements
of an array: it cannot answer "publications whose `author` list contains a"
(a full-text index would need Nouveau or Clouseau, not part of the image).
(2) Mango cannot aggregate; without a view, CouchDB has no way to count on
the server.

### Indexes

| Index | MongoDB | CouchDB |
|---|---|---|
| `author` | `author_1` (multikey) | view `by_author` (each author, `_count`) |
| `type_year` | `type_1_year_1` | Mango JSON index `type_year` and view `by_type_year` |
| `year` | `year_1` | view `by_year` (`_count`) |
| `venue` | — | view `by_venue` (`_count`) |

Each index is created alone and timed until it can answer: `createIndex`
returns once the index is built; a CouchDB view query waits for the view to
be up to date (CouchDB gives up waiting after 60 s, `[fabric]
request_timeout`, while the indexer goes on: the query is then sent again).
Every CouchDB index is a design document of its own. Views are JavaScript
(the default query server); `_count` is the built-in reduce.

### Method

* **Parameters** (`bench/dblp_params.py`) are drawn from the JSON Lines file
  with a fixed seed (415), the same for both databases: 100 ids for
  `point_read`; 20 authors, one author of each of 20 documents drawn at
  random (an author is drawn in proportion to their publications), for
  `author_search` and `coauthors`; 20 ranges `(type, y1, y2)` of 1 to 3
  years among those with 100 to 10,000 publications, for
  `year_type_filter`; 1,000 documents as templates for the writes. They are
  cached next to the JSON Lines file (`dblp.params.json`).
* **Expected results.** The same script computes the expected result of
  every query from the file. Before any measurement of a step, every query
  runs once with each of its parameters and its result (count and digest of
  the ids or of the counts) must be the expected one, or the step stops.
  The same comparison is made after every measured execution.
* **Measurements.** The check round is the first warm-up (`--warmup` adds
  more). Then each (query, variant) runs `--repetitions` times over all its
  parameters; each execution is timed by the client (`time.perf_counter`,
  monotonic) from the request to the complete result in Python, documents
  decoded, client-side work (top 20, co-author counts) included.
  Scans (`noindex` variants) use `--scan-params` parameters and
  `--scan-repetitions` repetitions: a scan of CouchDB takes minutes.
* **Writes.** `--write-batch` documents (copies of the drawn documents with
  new ids) are inserted, updated (title) and deleted, one batch each, in
  both states (without, then with indexes); the database ends as it started.
  MongoDB: `insert_many`, `bulk_write` of `$set`, `delete_many`, with
  `{w: 1, j: true}`. CouchDB: `_bulk_docs`; an update or a delete first
  reads the current revisions, as CouchDB requires (2 requests, as in the
  YCSB binding).

Settings (`[dblp]` of a mode):

| Setting | Normal | Test |
|---|---|---|
| `dataset`, `sample_size` | `full` (`$DBLP_DIR/dblp.jsonl`, database `dblp`) | `sample` of 100,000 documents (database `dblp_sample`) |
| `steps`, `queries` | `prepare`, `noindex`, `build`, `index`, `cold`; all queries | same |
| `repetitions`, `warmup` | 10, 1 | 1, 1 |
| `scan_params`, `scan_repetitions` | 3, 3 | 1, 1 |
| `write_repetitions`, `write_batch` | 10, 1,000 | 1, 1,000 |
| `cold_repetitions` | 3 (a restart before each series) | 1 |
| `compaction` | `true`: compact before measuring the disk | same |
| `ingest` | `false`: `true` empties the database and loads the whole file again, timed (`ingest` rows) | same |
| `seed` | 415 | same |

### Choices that shape the results

* **Where the work is done.** CouchDB answers the aggregations from views
  that keep their counts up to date: a query reads precomputed counts, and
  the work is paid when the index is built and refreshed. MongoDB computes
  them at every query, and its secondary indexes do not help these `$group`
  pipelines (the plans show `COLLSCAN`). Query times must be read with the
  build times.
* **Index maintenance.** MongoDB updates its indexes during each write.
  CouchDB updates them when they are next queried: with indexes, the time
  to bring them up to date after each write batch is measured apart
  (`index_refresh`), so that write and refresh can be added up.
* **Top lists.** A CouchDB view cannot sort groups by count: the client
  reads every group (3.9 million for `top_authors`, by pages of 100,000) and
  keeps the top 20. MongoDB sorts on the server.
* **Co-authors.** MongoDB counts them on the server. CouchDB returns the
  author's publications and the client counts: a view of author pairs would
  be quadratic in the number of authors of a publication (up to 450).
* **Bounded results.** Searches return full documents, in both databases;
  the filter ranges are drawn among those with 100 to 10,000 results so that
  no query is dominated by the transfer of a huge result.
* **Clients.** `pymongo` 4.18 (with its C extensions) and `requests` over
  keep-alive HTTP: each database through its usual Python client, both in
  the same container.

## PostgreSQL baseline

The relational comparison of part B: the same 7 queries on PostgreSQL 17,
over a hybrid schema that keeps the document and the columns the queries
filter on.

```sql
CREATE TABLE publications (
    id    text primary key,
    type  text,
    year  int,
    venue text,
    doc   jsonb not null
);
```

The loader COPYs the JSON Lines file into a temporary table and inserts it in
one statement, so the columns and the jsonb document are built server-side.
Four indexes, each built alone and timed like the others: GIN on the author
array (author search, co-authors), and B-trees on `(type, year)`, `year` and
`venue`, which the planner may use for the filters and the groupings (at the
small sizes a full-table aggregate is cheaper than the B-tree, which is
expected). The queries are in
`bench/dblp_queries.py`; the writes insert, update and delete batches of
documents like the other two.

```bash
uv run bench postgres --config bench/presets/sizes/1k.toml --run-dir results/<stamp>_dblp
```

The command starts the `postgres` service (its own compose profile: a plain
`up` never starts it), stops MongoDB and CouchDB first (the three share
their CPUs), loads the sample into `dblp_sample`, runs the steps of the
config in the benchmark client with the same parameters, repetitions and
result checks, and appends its rows to the `results.csv` of that DBLP run.
One point of the scaling series therefore keeps the three databases together,
and `analysis/scaling.py` plots them in the same panels.

`uv run bench run custom` includes PostgreSQL in both selected parts by default.
YCSB uses the `postgrenosql` binding and the PostgreSQL driver from the client
image; each record is one JSONB document.
DBLP uses the same PostgreSQL baseline described above. Use
`--without-postgres` for the document stores alone, or `bench postgres` to
add the DBLP baseline to an existing DBLP run. The standard DBLP baseline
covers the warm DBLP steps. The per-run comparison report focuses on the
two document stores. Raw CSVs and the scaling analysis include all three engines.

## The scaling series

One point per size, both parts, three databases:

| Preset | YCSB records | DBLP documents |
|---|---:|---:|
| `bench/presets/sizes/1k.toml` | 1,000 | 1,000 |
| `bench/presets/sizes/10k.toml` | 10,000 | 10,000 |
| `bench/presets/sizes/100k.toml` | 100,000 | 100,000 |
| `bench/presets/sizes/1m.toml` | 1,000,000 | 1,000,000 |

```bash
make scaling-run MACHINE=<machine>   # the four sizes in order, about 13 h
make scaling     MACHINE=<machine>   # series.csv, fits.csv, points.csv, scaling.png
```

Each machine files its runs in `results/<host>/`, named after its host, so two
people never overwrite each other's series (`MACHINE` defaults to the host name,
lowercased). The
analysis of one machine reads only that directory. A run started by hand writes
at the top level of `results/`; move its three directories into
`results/<machine>/` before the analysis.

One size, for a smoke test:

```bash
uv run bench run custom --config bench/presets/sizes/1k.toml --yes
uv run python3 analysis/scaling.py --results results
```

The sizes must run in order: each point replaces the `dblp_sample` database.
The analysis reads every run of the directory it is given whose `meta.txt`
points at a preset of `bench/presets/sizes/`, keeps the latest run of each size
and part, and writes the four files to `<results>/<stamp>_scaling/`. A machine
directory is never read implicitly: it holds directories, and the analysis looks
for `meta.txt` at the top level.

## Cold and warm cache

* **Warm** (all the measurements above): each series runs after a warm-up,
  the database having just served the same queries (YCSB: the run follows
  the load at once).
* **Cold**: the runner stops the database and starts it again right before
  the series, so its own caches are empty: the WiredTiger cache of MongoDB,
  the B-tree caches and open files of CouchDB, the JavaScript processes of
  its views. DBLP: each (query, variant) of the index state runs once over
  its parameters after its own restart, `--cold-repetitions` times; the
  `cold` rows are compared with the warm ones (`dblp_cold_warm.png`). YCSB
  (`--cache cold`): load, restart, run, for each workload.
* **The page cache** of the kernel the containers run on (the host on
  Linux, the virtual machine of Docker Desktop on Windows and macOS) keeps
  the files of a stopped container. Without `drop_caches`, "cold" means
  "database caches empty, files possibly still in memory". With
  `[run] drop_caches = true`, the runner also empties that page cache
  (`sync`, then `3` written to `/proc/sys/vm/drop_caches`, from a privileged
  container: no sudo needed, on any system) after stopping the database: a
  cold start from the disk.
* `meta.txt` records which kind of cold start a run used (`drop_caches`).

## Disk usage

The size of the files depends on their history (CouchDB appends every
change, including the garbage of a bulk load; WiredTiger keeps freed
space). Sizes are therefore measured **after an explicit compaction**, of the
data in `prepare` and of the data and every index after `build` (MongoDB
`compact`; CouchDB `_compact` of the database and of every design document;
automatic compaction is off). Rows `phase=disk`: `file_bytes` (on disk:
MongoDB `storageSize` and index sizes, CouchDB `sizes.file` of the database
and of each index) and `logical_bytes` (MongoDB uncompressed BSON, CouchDB
JSON of the documents, or active part of an index). The compaction times are
recorded too (`phase=compaction`). The `size_bytes` of `index_build` is the
size right after the build, before compaction.

## Statistics and charts

How to read and use them: [Analysing the results](#analysing-the-results).
Definitions (`bench/report.py`, assembled by `bench/analyze.py` into
`results/<date>_report/`):

* `data/summary.csv`: for every (database, workload, variant, phase, operation,
  cache, metric), the number of values, **median, p95** (linear
  interpolation between ranks), **min, max**, mean and standard deviation.
  YCSB: over the repetitions (each value is the summary YCSB computed for one
  run); DBLP queries: over every execution (all parameters, all
  repetitions).
* The tables of the run (YCSB throughput and latencies, DBLP query
  latencies warm and cold, index builds, disk usage, writes), in
  `report.html` and `report.md` after the comparison at a glance.
* Charts (`charts/`), MongoDB in blue and CouchDB in orange everywhere (a pair validated
  for colour-vision deficiencies): `ycsb_throughput_run.png`,
  `ycsb_throughput_load.png`, `ycsb_latency_p95.png`,
  `dblp_query_latency.png` (median and min–p95 per query and variant, log
  scale: the latencies span from 0.3 ms to minutes), `dblp_cold_warm.png`,
  `dblp_indexes.png` (build time and size), `dblp_writes.png` (with the
  index refresh of CouchDB stacked on its writes).

## Modes and progress

`uv run bench run MODE`:

| Mode | What | Duration (reference machine) |
|---|---|---|
| `test` | every step of both parts on reduced data: YCSB 1,000 records and operations, 1 repetition; DBLP on a random sample of 100,000 documents, 1 repetition. Does everything work? Results in `results/dev-...` (ignored by git) | ~10-15 min |
| `normal` | the complete benchmark, with the settings of `bench/presets/normal.toml` (each setting is described there) | ~9-10 h (YCSB ~3 h, DBLP ~6-7 h) |
| `custom` | your settings: copy `custom.example.toml` to `custom.toml` (git ignores it) and keep the keys you change; missing keys are those of `normal`. `--config FILE` for another file. Unknown keys or values are refused before anything runs | yours |

Before it starts, `run` shows the plan (databases, settings, resources,
number of steps) and its **estimated duration and end time**, with a
warning if the machine is not on AC power or not in the performance
profile, then asks for confirmation (`--yes` skips it, `--plan` only shows
it). The estimates come from the durations measured on the reference
machine (`bench/plan.py`), scaled with the data size.

During the run, the terminal shows, under the output of the steps:

```text
[31/146] DBLP · CouchDB · build · build/author/view  ━━━━━━━━━━━╸━━━━━━━━  62%  21 min 10 s / ~34 min 05 s
Total (normal)                                        ━━━━━━━━━╸━━━━━━━━━━━  41%  3 h 52 min elapsed · ~5 h 20 min left · ends ~03:41
```

* the current step: its number out of the total, its label, the item in
  progress (a YCSB phase, a DBLP query and variant, an index build, a
  compaction...), reported live by the client (YCSB status lines, CouchDB
  indexer and compaction tasks, executions of each query), and its time
  against its estimate;
* the whole run: its progress weighted by the estimated durations, the
  time elapsed, and the time left, which is the estimate of what remains
  corrected by the speed observed so far, with the expected end.

When the output is not a terminal (redirected to a file), a progress line
is printed at each step and every minute instead. `results/progress.json`
holds the same state: `uv run bench status` shows it from another terminal
(and says if the run has stopped updating it).

The random sample is drawn by `dblp/sample_jsonl.py --size N` (seed 415)
into `dblp-random-N.jsonl`, with a manifest: unlike `--limit` of the
converter, it keeps the proportions of the complete file.

### Validation on the complete data (2026-09-27, not official)

The runner was run on the 8,777,600 documents with 2 repetitions,
1 parameter and 1 repetition for the scans, 2 write repetitions
(`results/dev-dblp-full`, and `results/dev-dblp-full-couchdb` for the
CouchDB indexes, after the fix of the 60 s wait), in the `performance`
power profile. **Every query of every variant returned the expected
results in both databases.** Orders of magnitude (median per execution):

| Query | MongoDB `noindex` | MongoDB `index` | CouchDB `noindex` | CouchDB `mango` | CouchDB `view` |
|---|---:|---:|---:|---:|---:|
| `point_read` (primary) | 0.3 ms | | 1.4 ms | | |
| `author_search` | 6.2 s | 0.4 ms | 270 s | — | 4.9 ms |
| `year_type_filter` | 5.5 s | 8.1 ms | 262 s | 121 ms | 99 ms |
| `per_year` | 9.5 s | 10.0 s | — | — | 56 ms |
| `top_venues` | 12.4 s | 12.6 s | — | — | 2.4 s |
| `top_authors` | 73 s | 74 s | — | — | 113 s |
| `coauthors` | 6.7 s | 1.0 ms | 268 s | — | 6.1 ms |

| Index build | MongoDB | CouchDB |
|---|---|---|
| `author` | 51 s, 320 MB | view: 2,045 s, 11.5 GB |
| `type_year` | 18 s, 49 MB | Mango: 380 s, 2.0 GB; view: 901 s, 930 MB |
| `year` | 16 s, 49 MB | view: 809 s, 866 MB |
| `venue` | — | view: 808 s, 658 MB |

Batches of 1,000 documents (median): MongoDB insert / update / delete
14 / 48 / 9 ms without indexes and 198 / 52 / 33 ms with them (index
maintenance); CouchDB 80 / 235 / 204 ms without and 88 / 230 / 199 ms with
them, plus 946 / 541 / 665 ms to bring the views up to date afterwards.

CouchDB index sizes are those of the files right after the build, before
any compaction (automatic compaction is off): they overstate the space the
indexes need. The view builds use about 2 of the 4 CPUs of the container:
one JavaScript process per shard (`q=2`).

---

# Running YCSB by hand

To run one YCSB workload outside a whole run (to try a setting, to debug a
binding), in the benchmark client, with the database running
(`docker compose -f docker/docker-compose.yml up -d mongodb`, or `couchdb`):

```bash
docker compose -f docker/docker-compose.yml run --rm client python -m bench.ycsb --database mongodb --run-dir results/dev-try --repetition 1 --workloads workloada --records 1000 --operations 1000
```

As in a run, the benchmark database is emptied, loaded, then the workload
runs: the YCSB output and exports go to
`results/dev-try/ycsb/workloada/mongodb/` (`load-1.log`, `run-1.json`...),
the measurements to `results/dev-try/results.csv` (`dev-` directories are
ignored by git). `--phases load` or `--phases run` runs one phase only (a
run needs a loaded database, or most reads return `NOT_FOUND`). The other
options: `python -m bench.ycsb --help`. For several workloads, databases or
repetitions, a custom run is simpler (`uv run bench run custom`, see
[Modes and progress](#modes-and-progress)).

---

# Methodology notes

Choices made so that the two databases are measured on equal terms:

* **Durability** — CouchDB syncs every write to disk before answering. MongoDB,
  by default, acknowledges a write before its journal is on disk; `journal=true`
  in `conf/mongodb.properties` makes it wait too. Remove it to measure the
  default behavior, and say so in the report.
* **Same data model** — the record key is the document `_id` and fields are
  strings, in both bindings.
* **Scans** — both return the records following the start key in key order
  (MongoDB sorts on `_id`, CouchDB uses `_all_docs`).
* **Updates** — CouchDB needs two round trips (read the revision, write the
  document) where MongoDB needs one. This is how CouchDB works, not a bias of
  the client, but it explains part of the difference.
* **Conflicts** — with several threads, two CouchDB updates of the same
  document can collide; they are reported as `Return=CONFLICT` (failed
  operations), not retried.
* **Fresh state** — each run starts from an empty database loaded with the
  same records, and the order of the databases alternates between repetitions.
* **Size** — with 1,000 records a run lasts about a second and fits in memory:
  it mostly measures the network and the JVM start. Use at least 100,000
  records and several repetitions for the report.

---

# Part B — DBLP

Realistic documents: the publications of the [DBLP](https://dblp.org/xml/)
bibliography, converted once into JSON Lines and loaded **identically** into
both databases. This part covers the conversion, the loading and its
verification; the queries and their indexes come later.

```text
dblp.xml + dblp.dtd ──► dblp/dblp_to_jsonl.py ──► dblp.jsonl + dblp.manifest.json
                                                    │
                        ┌───────────────────────────┴──────────────────────────┐
              dblp/load_mongodb.py                                   dblp/load_couchdb.py
     (mongoimport → dblp.publications)                        (_bulk_docs → database dblp)
                        └───────────────────────────┬──────────────────────────┘
                                          dblp/verify_load.py
```

## Getting the DBLP data

Two files of the DBLP dump (<https://dblp.org/xml/>, updated every day):

| File | Download | Size |
|---|---|---|
| `dblp.xml.gz` | <https://dblp.org/xml/dblp.xml.gz> | 1.1 GB (5.3 GB uncompressed) |
| `dblp.dtd` | <https://dblp.org/xml/dblp.dtd> | 13 kB |

Put both **in the parent directory of the repository**, next to it (or in
a directory of your choice, given by the environment variable `DBLP_DIR`):

```text
Advanced Database/          # any name
├── advanced-databases/     # this repository
├── dblp.xml.gz
└── dblp.dtd
```

With a web browser (click the links, then move the two files there), or
from that directory:

```bash
curl -LO https://dblp.org/xml/dblp.xml.gz    # Windows PowerShell: curl.exe instead of curl
curl -LO https://dblp.org/xml/dblp.dtd
```

Then `uv run bench data`, from the repository, uncompresses `dblp.xml.gz`
into `dblp.xml` (the archive is kept; delete it afterwards to save 1.1 GB)
and converts it into `dblp.jsonl`: about 10 minutes, 9 GB more on the disk.
Nothing else is needed, on Linux, Windows or macOS.

* **A file of a few kB instead of 1.1 GB** is the page dblp.org sometimes
  shows to check that the visitor is not a robot: `bench data` says so.
  Download it again with a web browser.
* **Any day's dump works.** The benchmark was developed on the dump of
  2026-09-26 (8,777,600 publications); a newer one has a few more:
  `bench data` lists the differences and records them in
  `dblp.manifest.json` (`count_check`). It stops only if a type of
  publication has lost more than a tenth of its records (a truncated file).
  Numbers measured on different dumps are close but not strictly
  comparable: each run records the fingerprint of its data
  (`jsonl_sha256` in `meta.txt`), and for results compared across machines
  the group can share one `dblp.xml.gz`.
* To check the download (optional): `md5sum dblp.xml.gz` (macOS:
  `md5 dblp.xml.gz`; Windows: `Get-FileHash -Algorithm MD5 dblp.xml.gz`)
  must print the value of <https://dblp.org/xml/dblp.xml.gz.md5>.

## Setup

**Data.** `dblp.xml` and `dblp.dtd` stay **outside the repository**, in
`DBLP_DIR`: by default the parent directory of the repository (resolved from
the location of the scripts, not from the current directory). The scripts
never copy, move or modify them; the generated files (3.9 GB) are
written next to them.

**Python.** The scripts of `dblp/` run with the packages of `uv.lock`:
`uv run bench data` and `uv run bench load` run them in the benchmark
client; by hand, `docker compose -f docker/docker-compose.yml run --rm
client python dblp/<script>.py ...` (in the client, where everything is
set), or `uv run python dblp/<script>.py ...` on the host.

**Configuration**, from environment variables only (no credentials in the
files of `dblp/`):

| Variable | Default | Used for |
|---|---|---|
| `DBLP_DIR` | parent of the repository | `dblp.xml`, `dblp.dtd`, generated files |
| `MONGO_INITDB_ROOT_USERNAME`, `MONGO_INITDB_ROOT_PASSWORD` | — (required) | MongoDB credentials |
| `COUCHDB_USER`, `COUCHDB_PASSWORD` | — (required) | CouchDB credentials |
| `COUCHDB_URL` | `http://localhost:5984` | CouchDB server |
| `DOCKER_NETWORK` | `docker_benchmark` | network of the stack (`docker network ls`) |
| `MONGO_HOST` | `mongodb:27017` | MongoDB on that network |
| `MONGO_IMAGE` | `mongo:7.0` | image providing `mongosh`, `mongoimport`, `mongoexport` |
| `MONGO_TOOLS` | — | `local`: run the MongoDB tools directly (set in the benchmark client) |

In the benchmark client, all of them are set by `docker-compose.yml` (the
credentials come from `docker/.env`), so the scripts run there as they are.

## Running the pipeline

```bash
uv run bench data      # dblp.xml.gz → dblp.xml → dblp.jsonl + manifest (~10 min)
uv run bench load      # → MongoDB dblp.publications and CouchDB dblp (n=1, q=2),
                       #   only where missing, then verify_load.py
uv run bench load --sample 200000   # a random sample, in the databases dblp_sample
```

The scripts can also be run one by one (every script has a `--help`), in
the client:

```bash
docker compose -f docker/docker-compose.yml run --rm client python dblp/dblp_to_jsonl.py
docker compose -f docker/docker-compose.yml run --rm client python dblp/load_mongodb.py
docker compose -f docker/docker-compose.yml run --rm client python dblp/load_couchdb.py
docker compose -f docker/docker-compose.yml run --rm client python dblp/verify_load.py
```

`dblp_to_jsonl.py --limit N` converts only the first N publications: they
are not a representative sample (mostly encyclopedia entries and data
sets), it only checks that the conversion works. `dblp/sample_jsonl.py
--size N` draws a random one (what `--sample` uses).

No script deletes data unless asked: `load_mongodb.py` refuses a non-empty
collection without `--drop`, `load_couchdb.py` an existing database without
`--recreate`, the converter an existing output without `--force`, and
`bench load` a database holding other documents without `--force`.

## Document schema

One document per publication, **the same JSON text in both databases** (the
JSON Lines file is loaded as it is, and `verify_load.py` checks it):

```json
{"_id": "journals/ict-express/YadavYPS23", "type": "article", "mdate": "2023-08-28",
 "author": ["Ashutosh Kumar Yadav", "Suneel Yadav", "Anshul Pandey", "Adão Silva"],
 "title": "On the secrecy performance of RIS-enabled wireless communications over Nakagami-m fading channels.",
 "pages": ["452-458"], "year": 2023, "volume": "9", "journal": "ICT Express", "number": "3",
 "ee": ["https://doi.org/10.1016/j.icte.2022.04.003", "https://www.wikidata.org/entity/Q118211207"],
 "url": ["db/journals/ict-express/ict-express9.html#YadavYPS23"]}
```

| JSON field | Type | Rule |
|---|---|---|
| `_id` | string | the DBLP `key` (unique, ASCII, never starts with `_`) |
| `type` | string | the element name: `article`, `inproceedings`, `proceedings`, `book`, `incollection`, `phdthesis`, `mastersthesis`, `data` |
| `mdate`, `cdate` | string `YYYY-MM-DD` | record attributes; `cdate` only when present (one record); strings, since CouchDB has no date type |
| `publtype` | list of strings | the tokens of the attribute (`"informal withdrawn"` → `["informal", "withdrawn"]`), only when present |
| `year` | integer | absent when the record has none (2,647 records) |
| `author`, `editor`, `ee`, `cite`, `note`, `isbn`, `school`, `cdrom`, `pages`, `url`, `crossref`, `publisher` | **always** a list of strings | in document order, even with one element |
| `title`, `booktitle`, `journal`, `volume`, `number`, `month`, `series`, `stream`, `rel`, `address`, `publnr`, `chapter` | string | never repeated in the dump |

Absent fields are omitted (never `null` or `[]`). Field names are the XML
element names, so every field can be traced back to `dblp.dtd`.

Choices, and what they cost:

* **Lists.** A field is a list as soon as it appears twice in one record of
  the dump. For `pages`, `url`, `crossref` and `publisher` this happens in
  only 13 records, but always with different values (three publishers of a
  proceedings, two page ranges of a thesis...): keeping the first value would
  lose them. The type of a field is the same in every document.
* **Field attributes are dropped** to keep the documents homogeneous (strings
  and lists of strings). This loses the ORCID of 8.1 million author entries
  and 28,000 editor entries, the type of 2.65 million `ee` links (mostly
  `oa`, open access), `cite@label`, `note@type`, `series@href`, and the
  content of `rel`, which is in its attributes (8,003 `rel` become `""`). No
  record is dropped because of it.
* **Texts are kept as they are**: entities are resolved with the DTD, the
  inline markup of titles (`<i>`, `<sub>`, `<sup>`, `<tt>`) is removed but
  its text kept (`Nakagami-<i>m</i>` → `Nakagami-m`, `H<sub>2</sub>O` →
  `H2O`), and nothing is trimmed or normalized (58 values start or end with a
  space; `cite` values `"..."`, used by DBLP for unresolved citations, stay).
* **`www` records are excluded**: the 4,206,236 person pages are not
  publications.
* **Strictness.** Anything outside this schema stops the conversion: an
  unknown record type, field or record attribute, a repeated string field, a
  year that is not an integer. The counts are compared with the inventory
  of the reference dump (`EXPECTED_COUNTS` in `dblp_to_jsonl.py`, the dump
  of 2026-09-26: 4,461,976 articles, 3,972,553 inproceedings, 157,236
  phdthesis, 71,215 incollection, 65,566 proceedings, 27,382 data, 21,645
  books, 27 mastersthesis, **8,777,600 publications**): another dump is
  reported (`count_check` in the manifest), a type of at least 10,000
  records that lost more than a tenth of them stops the conversion.

The conversion streams the XML (`lxml.etree.iterparse`, each record cleared
once written): memory stays constant, about 40 MB. It passes
`resolve_entities=True` explicitly: since lxml 5, the default only resolves
internal entities, and with libxml2 ≥ 2.13 that rejects the parameter
entities of `dblp.dtd` (`%field;`). The DTD is a local file and the parser
never uses the network.

The manifest (`dblp.manifest.json`) records the counts per type, the size
and SHA-256 of `dblp.xml` and of the JSON Lines file, the git commit of the
converter, its duration and its peak RSS.

## Loading

Both loaders read the same file, with the same defaults: **batches of 1,000
documents, 1 worker** (`--batch-size`, `--workers`), recorded with the results.

| | MongoDB | CouchDB |
|---|---|---|
| Tool | `mongoimport` 100.18.0, in a throwaway `mongo:7.0` container (`docker run --rm`) on the stack network, `DBLP_DIR` mounted read-only | `load_couchdb.py`: `POST /dblp/_bulk_docs` over keep-alive HTTP sessions (`requests`) |
| Target | database `dblp`, collection `publications` | database `dblp`, created with `n=1` and `q=2` (`--q`) |
| Durability | write concern `{w: 1, j: true}`: each batch is in the journal on disk before it is acknowledged, as with `journal=true` in part A | each batch is synced to disk before CouchDB answers |
| Failures | the summary line of `mongoimport` must report 0 failures | every document of every response is checked; failures (conflicts, errors) go to `failures.jsonl` and make the script fail |

* **CouchDB `n=1`, `q=2`.** The node is alone, so each document is stored
  once: CouchDB caps `n` at the number of nodes anyway (the `ycsb` database,
  created with the default `n=3`, reports `n=1` too), and every write was
  answered `201 Created` (`202 Accepted`, a write quorum not met, is accepted
  as well, and the codes returned are recorded). `q=2`, two shards per
  database, is the CouchDB default and was kept (see
  [Infrastructure](#infrastructure)).
* The lines of the file are sent to CouchDB **unchanged** (the request body
  is built from the raw lines), so the documents cannot differ from the file.
* `mongoimport` gets the directory of the file at `/dblp` in its container:
  the `mongo` image declares volumes under `/data`, which a read-only mount
  there would break.
* The load times are **not official measurements**: the machine is not yet
  configured for benchmarks (no resource limits, both databases running,
  power state recorded but not controlled), and the MongoDB time includes
  the start of its container (about one second).

## Verification

`verify_load.py` checks the two properties the benchmark relies on:

1. **Complete**: the total, the number of documents of each type, and the
   number of documents with an integer / absent `year`, in MongoDB and in
   CouchDB, equal the manifest. MongoDB computes them (an aggregation);
   CouchDB has no index to do it yet, so every document is read through
   `_all_docs` (about 10 minutes for the complete file).
2. **Identical**: 1,000 line numbers are drawn with a fixed seed (415,
   `--seed`); these documents are compared field by field, values and types,
   between the file, MongoDB (exported with `mongoexport` in relaxed Extended
   JSON) and CouchDB (without its `_rev`).

It exits with status 1 and lists the differences otherwise.

## Results

Each step writes a directory `results/dblp/<date>_<step>/`:

| File | Content |
|---|---|
| `meta.txt` | parameters, versions, git commit, machine and **power state** (AC adapter, platform profile, CPU governor), as `key=value` lines |
| `load.json` | documents written/failed, duration, documents/s, database sizes (loaders) |
| `mongoimport.log`, `failures.jsonl` | log of `mongoimport`; CouchDB failures (only if any) |
| `verify.json` | count table and sample comparison (verification) |

## First complete run (2026-09-27, not official)

Recorded to check the pipeline end to end, in the conditions of the
machine at the time: laptop **on battery, `low-power` profile**, no resource
limits, both databases running, 2 to 3 GB of the host in swap. They show the
orders of magnitude, they are not benchmark results.

| Step | Result |
|---|---|
| Conversion | 8,777,600 publications (4,206,236 `www` skipped), counts = inventory; 471 s; `dblp.jsonl` 3.87 GB; **peak RSS 40 MB** |
| MongoDB load | 8,777,600 documents, 0 failures; 426 s (20,600 documents/s); data 4.32 GB, on disk 1.93 GB (compressed) + 0.17 GB `_id` index |
| CouchDB load | 8,777,600 documents, 0 failures, 8,778 requests all answered `201`; 1,398 s (6,300 documents/s); file 7.79 GB before compaction (5.30 GB active, 3.57 GB of documents) |
| Verification | counts per type, total and year types identical to the manifest in both databases; 1,000 documents identical in the file, MongoDB and CouchDB; 10 min (9.5 min to read CouchDB) |

Results: `results/dblp/2026-09-27_15-58-57_load-mongodb`,
`results/dblp/2026-09-27_16-06-40_load-couchdb`, `results/dblp/2026-09-27_16-30-13_verify`; the
manifest of the conversion is next to `dblp.jsonl`.

---

# Limitations

What the results do and do not show:

* **One machine, one node.** A laptop (8 cores, 12 GB), both databases on a
  single node, the client on the same host (its own CPUs, the Docker
  network). Nothing here measures replication, sharding or a real network.
* **One client thread.** The measurements are latencies of operations run
  one after the other (and YCSB throughputs at 1 thread), not the behaviour
  under concurrent load.
* **Different clients.** Part A: the core of YCSB 0.17.0 is the official
  one, but the MongoDB binding was rewritten for the Java driver 5.5.1
  (values stored as strings, writes journaled) and the CouchDB binding is
  new (HTTP, an update or delete needs a read first). Part B: `pymongo`
  against `requests`; for CouchDB, part of some queries runs in the client
  (top 20, co-author counts), and its time is counted. See
  [Methodology notes](#methodology-notes) and
  [Choices that shape the results](#choices-that-shape-the-results).
* **Durability is equal, not free**: every write waits for the disk (MongoDB
  journal, CouchDB fsync), which makes both slower than their defaults
  without it.
* **Cold cache**: database caches empty; the page cache of the host too
  only with `--drop-caches` (recorded in `meta.txt`).
* **Index choices**: CouchDB views are JavaScript (the default; Erlang
  views would build faster), Mango cannot index arrays, `q=2` limits a view
  build to two processes; MongoDB cannot index the venue expression. Disk
  sizes are those after compaction.
* **Few scans**: the queries without index run 3 parameters × 3
  repetitions by default (a CouchDB scan takes minutes).
* **Data**: YCSB data (100 MB) fits in memory; DBLP (3.9 GB of JSON, 8.8
  million documents) does not fit in the 4 GB of a database container. One
  DBLP dump (2026-09-26).
* **Runs named `dev-`** in `results/` are development and validation runs,
  not official measurements.

---

# Tests

The tests of the YCSB bindings need Java and Maven on the host (Linux), with
the databases running (`uv run bench setup`), from `YCSB-0.17.0/`:

```bash
mvn test -pl site.ycsb:mongodb-binding,site.ycsb:couchdb-binding -am
```

The tests use a separate `ycsb_test` database and read their connection
settings from `conf/`. They are skipped when a database is not running.

The unit tests of the runner, of the analysis and of part B check the logic
of the code on tiny hand-written data (a 10-publication XML file with its
own DTD, a few JSON Lines documents, small settings files, synthetic runs):
no Docker, no database, under a second. They do not measure anything; the benchmark itself is checked by
its test mode, `uv run bench run test` (see [Modes and progress](#modes-and-progress)).

```bash
uv run bench test        # unit tests (pytest)
```

---

# Changes from upstream YCSB 0.17.0

* Only `core`, `binding-parent`, `distribution`, `mongodb`, `couchdb` and
  `postgrenosql` are kept (the `jdbc` binding is dropped);
  `bin/bindings.properties` and the `distribution` module list them.
* `mongodb/` — rewritten for the MongoDB Java driver 5.x.
* `couchdb/` — new binding (CouchDB has no binding upstream).
* `postgrenosql/`: binding source from upstream 0.17.0, with read and scan
  over all fields fixed for the JSONB record and the PostgreSQL JDBC driver 42.7.9.
* `bin/ycsb.sh` — fixed the build check (it reported a successful build as a
  failure) and the argument passing (arguments containing spaces were split).
* Removed: `bin/ycsb` (Python 2 only), `.travis.yml`, and the unused logging
  configuration of the bindings.

---

# Troubleshooting

| Symptom | Cause |
|---|---|
| `[READ], Return=NOT_FOUND` for every operation | the database was not loaded: `--phases run` without a `--phases load` before, see [Running YCSB by hand](#running-ycsb-by-hand) |
| MongoDB container restarting in a loop | MongoDB 8 on a recent kernel, see Configuration |
| `docker compose up` does not become healthy | `docker compose -f docker/docker-compose.yml logs` |
| CouchDB container exits at once, code 1, no log | a file mounted read-only under `/opt/couchdb`, see [Infrastructure](#infrastructure) |
| `set it in docker/.env` when starting the stack | `docker/.env` is missing: `uv run bench setup` creates it |
| `Docker does not answer` | Docker is not installed or not started (Docker Desktop on Windows/macOS) |
| `the image benchmark-client:1 is missing`, `YCSB is not built` | `uv run bench setup` |
| A container does not start: `cpuset ... invalid` | the CPU sets of `docker/.env` do not exist on this machine: remove them, `bench` computes them |
| `bench status` says the run has probably stopped | the run was interrupted (terminal closed, machine asleep): start it again; `bench load` keeps the loaded data |
| Scripts fail in the client after a clone on Windows (`\r: command not found`) | line endings: `.gitattributes` keeps LF; clone again, or `git add --renormalize .` |
