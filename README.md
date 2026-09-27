# YCSB Document Database Benchmark

Benchmark of two document databases, **MongoDB** and **CouchDB**, with a
customized **YCSB 0.17.0** (only the core and these two bindings).

---

# Project layout

```text
advanced-databases/
├── docker/docker-compose.yml   # the databases (server side)
├── conf/                       # how YCSB connects to each database (client side)
│   ├── mongodb.properties
│   └── couchdb.properties
├── scripts/
│   ├── setup.sh                # start the databases, prepare CouchDB, build YCSB
│   ├── bench.sh                # reset → load → run → export, for every combination
│   └── reset.sh                # empty the benchmark databases
├── analysis/
│   ├── results.py              # reading/checking of the YCSB JSON exports
│   └── summarize.py            # CSV tables + charts of a benchmark run
├── results/                    # one directory per benchmark run (created by bench.sh)
└── YCSB-0.17.0/                # YCSB core + the mongodb and couchdb bindings
```

The three concerns are kept apart: **where** to run (`conf/`), **what** to run
(the workload files) and **how** to run it (`scripts/`). YCSB accepts several
`-P` files, so a workload and a connection file are simply combined.

---

# Requirements

* Java 8+ (tested with Java 21)
* Maven 3.1+
* Docker with Compose v2 (`docker compose`)
* curl, Python 3 (plus `matplotlib` for the charts, optional)
* A bash shell: Linux, macOS, or WSL / Git Bash on Windows

---

# Quick start

```bash
scripts/setup.sh                       # databases up + YCSB built
scripts/bench.sh                       # full benchmark (long: see below)
python3 analysis/summarize.py results/<date>
```

A quick check that everything works (a few seconds per combination):

```bash
scripts/bench.sh -n 1000 -o 1000 -r 1 workloada
```

## `scripts/bench.sh`

For every repetition, workload and database, the script empties the database,
loads it (`load` phase) and benchmarks it (`run` phase). Both phases are
exported as JSON and checked: the load must insert every record, and failed
operations of the run are reported.

```text
scripts/bench.sh [options] [workload...]

  workload             workload file name (looked up in workloads/, then in
                       YCSB-0.17.0/workloads/) or path. Default: workloada to workloadf.
  -d, --databases LIST comma-separated databases (default: mongodb,couchdb)
  -n, --records N      records loaded before each run (default: 100000)
  -o, --operations N   operations of each run (default: 100000)
  -t, --threads N      YCSB client threads (default: 1)
  -r, --repetitions N  repetitions of each (workload, database) (default: 3)
  -O, --output DIR     output directory (default: results/<date>)
```

Custom workloads go in a `workloads/` directory at the root of the project;
they take precedence over the YCSB ones with the same name.

## Results

```text
results/<date>/
├── meta.txt                          # parameters, versions, machine, git commit
├── workloada/mongodb/load-1.json     # YCSB export of each phase and repetition
├── workloada/mongodb/run-1.json
├── workloada/mongodb/run-1.log       # YCSB output (ignored by git)
├── ...
├── throughput.csv, latency.csv       # written by analysis/summarize.py
└── throughput_run.png, latency_avg.png, ...
```

`analysis/summarize.py` averages the repetitions (mean ± standard deviation)
and prints the tables as Markdown, ready for the report.

---

# Configuration

| What | Where |
|---|---|
| Server credentials, ports, versions | `docker/docker-compose.yml` |
| Client connection (URL, credentials, database) | `conf/mongodb.properties`, `conf/couchdb.properties` |
| Size of the benchmark | `scripts/bench.sh` options |
| Operation mix | workload files |

To change a password, change it in `docker/docker-compose.yml` **and** in the
matching `conf/*.properties`, then recreate the containers (`docker compose down -v`
in `docker/` deletes the data; `scripts/setup.sh` starts them again).

MongoDB is pinned to 7.0: MongoDB 8.x refuses to start on Linux kernels 6.19
and newer ([SERVER-121912](https://jira.mongodb.org/browse/SERVER-121912)).

---

# Running YCSB by hand

Always **load** before **run**, on an empty database (`scripts/reset.sh`):
a run on an empty database mostly returns `NOT_FOUND`, and a second load fails
on duplicate keys.

Linux / macOS, from `YCSB-0.17.0/`:

```bash
./bin/ycsb.sh load mongodb -P workloads/workloada -P ../conf/mongodb.properties -p recordcount=1000
./bin/ycsb.sh run  mongodb -P workloads/workloada -P ../conf/mongodb.properties -p operationcount=1000

./bin/ycsb.sh load couchdb -P workloads/workloada -P ../conf/couchdb.properties -p recordcount=1000
./bin/ycsb.sh run  couchdb -P workloads/workloada -P ../conf/couchdb.properties -p operationcount=1000
```

Windows PowerShell, from `YCSB-0.17.0\`:

```powershell
.\bin\ycsb.bat load mongodb -P workloads\workloada -P ..\conf\mongodb.properties -p recordcount=1000
.\bin\ycsb.bat run  mongodb -P workloads\workloada -P ..\conf\mongodb.properties -p operationcount=1000
```

Add `-p exportfile=<file>` to save the results (they are only printed otherwise).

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

# Tests

With the databases running (`scripts/setup.sh`), from `YCSB-0.17.0/`:

```bash
mvn test -pl site.ycsb:mongodb-binding,site.ycsb:couchdb-binding -am
```

The tests use a separate `ycsb_test` database and read their connection
settings from `conf/`. They are skipped when a database is not running.

---

# Changes from upstream YCSB 0.17.0

* Only `core`, `binding-parent`, `distribution`, `mongodb` and `couchdb` are
  kept; `bin/bindings.properties` and the `distribution` module list only them.
* `mongodb/` — rewritten for the MongoDB Java driver 5.x.
* `couchdb/` — new binding (CouchDB has no binding upstream).
* `bin/ycsb.sh` — fixed the build check (it reported a successful build as a
  failure) and the argument passing (arguments containing spaces were split).
* Removed: `bin/ycsb` (Python 2 only), `.travis.yml`, and the unused logging
  configuration of the bindings.

---

# Troubleshooting

| Symptom | Cause |
|---|---|
| `[READ], Return=NOT_FOUND` for every operation | the database was not loaded: run `load` before `run` |
| `[INSERT-FAILED]` on a load | the database was already loaded: `scripts/reset.sh` first |
| MongoDB container restarting in a loop | MongoDB 8 on a recent kernel, see Configuration |
| `docker compose up` does not become healthy | `docker compose -f docker/docker-compose.yml logs` |
