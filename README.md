# YCSB Document Database Benchmark

Benchmark of **MongoDB 7.0.43**, **CouchDB 3.5.2** and **PostgreSQL 17**,
driven by one Python command, `uv run bench`. PostgreSQL 17 is the relational
baseline required by the brief, not a third document database.

- **Part A, YCSB**: synthetic key-value workloads through a customized
  YCSB 0.17.0. PostgreSQL stores each record in a JSONB column.
- **Part B, DBLP**: the real DBLP bibliography, loaded as the same JSON
  documents into all three databases. PostgreSQL is a hybrid table with the
  columns the queries filter on and the document in a JSONB column.

The benchmark uses the same infrastructure, resources and parameters for the
three systems, one database at a time. The generated report compares the
measured systems and labels PostgreSQL as the baseline.

## Requirements

- **Docker** with Compose v2. On Windows and macOS use Docker Desktop; prefer a
  clone inside WSL, because files read from a Windows drive are slower in the
  containers.
- **uv**, which installs Python 3.12 and the pinned packages from `uv.lock`:
  Linux and macOS: `curl -LsSf https://astral.sh/uv/install.sh | sh`;
  Windows PowerShell: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
- About **40 GB** of free disk for the DBLP data, MongoDB, CouchDB and
  PostgreSQL.
- For measurements: AC power and the performance power profile. On Linux:
  `powerprofilesctl set performance`. On Windows: the High performance plan.

All commands are run from the repository root. Docker Desktop should have
enough CPUs and memory; the runner adapts the container resources to what
Docker sees.

## Quick start

1. Download [`dblp.xml.gz`](https://dblp.org/xml/dblp.xml.gz) (1.1 GB) and
   [`dblp.dtd`](https://dblp.org/xml/dblp.dtd) into the parent directory of the
   repository. `DBLP_DIR` can point somewhere else; details are in
   [DBLP data](#dblp-data).
2. Run the setup and the first data load:

   ```bash
   uv run bench setup        # Docker, docker/.env, client image, YCSB, all databases
   uv run bench data         # dblp.xml.gz -> dblp.xml -> dblp.jsonl, about 10 min
   uv run bench load         # all three databases, verified, about 40 min
   uv run bench run test     # the whole chain on reduced data, about 18 min
   ```

3. For a measurement, close other applications, connect the AC adapter and set
   the performance profile. Then run the point you need:

   ```bash
   uv run bench run normal      # the complete benchmark, about 11 h 20 min
   uv run bench run custom      # your settings in custom.toml
   uv run bench scaling --run   # the four-size series, then the analysis
   ```

   `bench run` shows the plan and its estimated duration before starting, then
   the progress live. `uv run bench status` shows the progress from another
   terminal.

4. After a run, the generated report is already written. To write it again or to
   analyse a previous run:

   ```bash
   uv run bench analyze         # asks which run; Enter selects the latest
   uv run bench analyze 1       # the latest run directly
   uv run bench analyze --open  # the same, and opens the report in a browser
   ```

The final scaling series does not need the full DBLP dump: its four fixed
samples are downloaded and verified by `uv run bench scaling --run`. After
`uv run bench setup`, the series can run directly.

`uv run bench test` runs the **unit tests** of the code, without Docker.
`uv run bench run test` runs the **benchmark test mode**, on reduced data.
They are different commands.

The runner warns if the machine is not on AC power or not in the performance
profile, and records the condition in `meta.txt`. Read the verdict before using
a report: "No" is not usable; "yes, with reservations" is usable only with the
stated caveats.

## Project layout

```text
advanced-databases/
  bench/                    the command, runner, presets, reports and tests
  dblp/                     Part B data pipeline: convert, sample, load, verify
  conf/                     YCSB connection settings (MongoDB, CouchDB)
  docker/                   compose stack, client image, .env.example, CouchDB settings
  analysis/                 YCSB export reader and the scaling fit
  results/                  one directory per run and its report
  YCSB-0.17.0/              YCSB core and the three bindings
  custom.example.toml       template of the custom mode
  pyproject.toml, uv.lock   Python project and the `bench` console script
```

`dblp.xml.gz` and `dblp.dtd` stay outside the repository, in `DBLP_DIR`. The
generated JSON Lines file is written there too.

The detailed methodology and the explanation of every field of the generated
report live in `report.html` (section "How to read this report"). This README
is the runbook.

## Commands

```bash
uv run bench setup                    # once, and after a change of uv.lock or the client image
uv run bench data                     # convert the DBLP dump to JSON Lines
uv run bench load [--sample [N]]      # load all three databases if missing, then verify
uv run bench run test|normal|custom   # one benchmark point
uv run bench scaling [--run]          # the four-size series and its analysis
uv run bench status                   # progress of the run in progress
uv run bench analyze [RUN] [--open]   # report of a run, with Excel and CSV
uv run bench test                     # unit tests
```

`bench run` measures one point. The selection of parts, databases, workloads,
queries and steps stays in the preset or in `custom.toml`; there are no extra
selection flags. `bench load` is optional because a run loads any missing data
before measuring. `bench scaling --run` runs the four size presets in order;
`bench scaling` without `--run` only analyses results already filed.

### Modes

| Mode | What it does | Duration |
|---|---|---:|
| `test` | Every step of both parts on reduced data: YCSB 1,000 records and operations, one repetition; DBLP on a 100,000-document random sample, one repetition. | ~18 min |
| `normal` | The complete benchmark: YCSB A-F with 100,000 records, 100,000 operations, one thread and 3 repetitions; full DBLP with 10 repetitions, index builds, writes, cold cache and compaction. | ~11 h 20 min |
| `custom` | Your settings. Copy `custom.example.toml` to `custom.toml`; missing keys come from `normal`. Use `--config FILE` for another file. | yours |

The normal mode is described in `bench/presets/normal.toml`. The test mode
inherits its settings from normal and reduces them. The test mode writes its
results under `results/dev-*`, which are not measurements.

`--plan` shows the plan without running. `--yes` skips the confirmation prompt.
The runner starts only the database being measured, stops the others, and
records the machine, containers, versions and power state in `meta.txt`.

## DBLP data

### Download

The DBLP dump is a pair of files:

| File | Download | Size |
|---|---|---:|
| `dblp.xml.gz` | <https://dblp.org/xml/dblp.xml.gz> | 1.1 GB, 5.3 GB uncompressed |
| `dblp.dtd` | <https://dblp.org/xml/dblp.dtd> | 13 kB |

Put both in the parent directory of the repository, or in the directory given
by `DBLP_DIR`:

```text
Advanced Database/          # any name
├── advanced-databases/     # this repository
├── dblp.xml.gz
└── dblp.dtd
```

`uv run bench data` uncompresses the archive, keeps it, and writes `dblp.jsonl`
and its manifest next to the downloaded files. It takes about 10 minutes and
writes about 9 GB.

A file of a few kB instead of 1.1 GB is the page dblp.org shows to check that
the visitor is not a robot; download it again with a browser. Any day's dump
works; the manifest records the counts and the SHA-256 of both the XML and the
JSON Lines. The converter stops if a publication type lost more than a tenth of
its records.

### Load and verify

```bash
uv run bench load                  # full data into all three databases
uv run bench load --sample 200000  # a random sample of 200,000 documents
uv run bench load --force          # empty a non-sample target and load it again
```

`bench load` loads MongoDB `dblp.publications`, CouchDB `dblp` and PostgreSQL
`dblp.publications`, only where the target is missing or incomplete. When it
loads something, it verifies the selected databases: total and per-type counts,
the year type, and a sample of 1,000 documents compared with the JSON Lines.
CouchDB has no index for the count; its verification reads every document and
takes about 10 minutes on the full data.

The sample target is `dblp_sample`; a sample is replaced without `--force`. A
full target that contains a different count is not replaced without `--force`.
`bench run` uses the same load and verification path before measuring, so
`bench load` does not need to be run twice. The loaders and the converter use
the same rules; `dblp/verify_load.py` can be run on its own for a selected
database.

The JSON Lines file is the same for all three databases. PostgreSQL keeps a
hybrid `publications` table:

```sql
CREATE TABLE publications (
    id    text primary key,
    type  text,
    year  int,
    venue text,
    doc   jsonb not null
);
```

The PostgreSQL loader copies the lines into a temporary table and builds the
columns and the JSONB document server-side. The JSON Lines document schema is
produced by `dblp/dblp_to_jsonl.py`; the PostgreSQL table is defined and
populated by `dblp/load_postgres.py`, and `dblp/verify_load.py` checks the
loaded fields.

## What is measured

### YCSB

Six workloads, one client thread, one repetition per point in the scaling
series (3 in normal):

| Workload | Mix |
|---|---|
| A | 50% reads, 50% updates |
| B | 95% reads, 5% updates |
| C | 100% reads |
| D | 95% reads of the latest records, 5% inserts |
| E | 95% short scans, 5% inserts |
| F | 50% reads, 50% read-modify-writes |

PostgreSQL uses the `postgrenosql` binding: each record is one JSONB document
in `ycsb_benchmark.usertable`. MongoDB and CouchDB use their bindings. Each
workload starts from a freshly loaded database. The load is recorded too.

### DBLP

Seven queries, with the same meaning and expected result in all three
databases:

| Query | Result |
|---|---|
| `point_read` | The publication with a given id |
| `author_search` | The publications of an author, full documents |
| `year_type_filter` | The publications of a type between two years, full documents |
| `per_year` | The number of publications per year |
| `top_venues` | The 20 venues with the most publications |
| `top_authors` | The 20 authors with the most publications |
| `coauthors` | An author's co-authors and their joint publication counts |

The parameters are drawn from the JSON Lines with a fixed seed (415), the same
for all databases: 100 ids, 20 authors, 20 year ranges and 1,000 write
templates. Every query is checked against the expected result computed from
the file before and after each measured execution.

The DBLP steps are `prepare` (clean, count, compact and disk without indexes),
`noindex` (queries and writes without secondary indexes), `build` (each index
built and timed alone, then compaction and disk), `index` (queries and writes
with the indexes) and `cold` (the indexed queries after a restart of the
database). The query variants are the fastest of the primary key, the
secondary indexes, CouchDB Mango and CouchDB views; the full scans are compared
separately. Writes are batches of 1,000 copies with new ids, inserted, updated
and deleted. The database ends as it started.

The query and index definitions are in `bench/dblp_queries.py` and
`bench/dblp_indexes.py`. The expected results and parameter generation are in
`bench/dblp_params.py`. The per-run report has the tables, charts and the
build, disk and write costs; the exact parameters and plans are in the run
directory.

## PostgreSQL baseline

PostgreSQL 17 is the relational comparison required by the brief. It is present
in both parts:

- **YCSB**: the `postgrenosql` binding with one JSONB document per record and
  the PostgreSQL driver from the client image.
- **DBLP**: the hybrid `publications` table above, the same seven queries in
  SQL, four indexes (GIN on the author array and B-trees on type/year, year and
  venue), and the same writes.

PostgreSQL is a normal database in `[run] databases`. `bench setup` starts it,
`bench load` loads and verifies it, `bench run` measures it and `bench analyze`
includes it in tables, charts, findings and the verdict. The generated report
labels it `PostgreSQL (baseline)`. There is no separate PostgreSQL command to
run.

The PostgreSQL baseline is the same data as the document stores, not a
different corpus. At small sizes the planner may choose a sequential scan over
a B-tree; the plans are recorded in `plans-postgres.json` with the other plans.

## Scaling series

The series has one point per size:

| Preset | YCSB records | DBLP documents |
|---|---:|---:|
| `bench/presets/sizes/1k.toml` | 1,000 | 1,000 |
| `bench/presets/sizes/10k.toml` | 10,000 | 10,000 |
| `bench/presets/sizes/100k.toml` | 100,000 | 100,000 |
| `bench/presets/sizes/1m.toml` | 1,000,000 | 1,000,000 |

```bash
uv run bench scaling --run   # 1K, 10K, 100K and 1M, then the analysis
uv run bench scaling         # series.csv, fits.csv, points.csv and scaling.png
```

Every size preset uses one repetition, the fixed DBLP sample of that size and
the DBLP steps `prepare`, `build` and `index`. The series is a scaling
measurement, not the full `normal` run. Run the sizes in order: each point
replaces the `dblp_sample` database.

The four samples are data, not Git content. `bench scaling --run` verifies their
three files per size before the first point, downloads `final-samples.tar.gz`
from the GitHub Release `final-samples` when a file is missing or is a known
legacy sample, extracts the twelve files into `DBLP_DIR` and checks the JSON
Lines SHA-256 values, their manifests and their parameters. A file with another
SHA-256 stops the command: remove it and run again to download the canonical
file. Both machines must use the same four samples; the series does not need
the full dump or `bench data`.

The same command sets the final resource profile for its four points:
`DB_CPUSET=4-5`, `CLIENT_CPUSET=6-7`, `DB_MEMORY=4096m`,
`CLIENT_MEMORY=2048m`, `MONGO_CACHE_GB=1.5`. The profile overrides the process
environment and `docker/.env` for the series, so no per-machine resource edit
is needed. The metadata of each point records the effective values.

The runs are filed under `results/<machine>/`; `--machine` selects the name.
The analysis reads only that directory, keeps the latest run of each size and
part, and writes its files into a timestamped `_scaling/` directory. A run
started by hand writes at the top level of `results/`; move its three
directories into `results/<machine>/` before the analysis.

For a single-point smoke:

```bash
uv run bench run custom --config bench/presets/sizes/1k.toml --yes
uv run python3 analysis/scaling.py --results results
```

This direct command runs the preset without the final resource profile or the
fixed-sample verification of `bench scaling --run`. Use `bench scaling --run`
for the official series.

## Results

A run writes `results/<date>_ycsb/`, `results/<date>_dblp/` and its report
`results/<date>_report/`. The report is written again at the end of the run.

| File | Content |
|---|---|
| `report.html` | The readable report: verdict, comparison at a glance, findings, tables and charts |
| `report.md` | The same in Markdown, with the charts in `charts/` |
| `<date>.xlsx` | Tables, statistics, every measurement and the conditions |
| `data/measurements.csv` | Every measured value, one per row |
| `data/summary.csv` | n, median, p95, min, max, mean and standard deviation per group |
| `data/comparison.csv` | The table at a glance, with numbers |
| `data/conditions.csv` | The settings, machine and versions of the run |
| `meta.txt` | Settings, machine, power state, versions and resources |
| `run.log` | The output of the run |
| `ycsb/` | YCSB exports and logs for Part A |
| `params.json`, `plans-*/`, `ingest-*/` | DBLP parameters, query plans and loads for Part B |

The report starts with **Usable for the report**. "No" means test mode,
measurement conditions, uncommitted code or an incomplete run. "Yes, with
reservations" means the run is usable but has fewer than 3 repetitions, a DBLP
sample, or a failed YCSB operation to mention. The final series uses one
repetition and DBLP samples, so its report is expected to be usable with
reservations. The detailed explanation of medians, p95, consistency, variants
and the cost of indexes is in the report itself, section "How to read this
report".

The generated report compares the databases actually measured and labels
PostgreSQL as the relational baseline. A run that measured only MongoDB and
CouchDB does not get a PostgreSQL column. The raw material stays in the run directories:
`plans-mongodb.json`, `plans-couchdb.json`, `plans-postgres.json`, the YCSB
exports and the load and verification outputs. `results/` is not cleaned
automatically; `dev-` and smoke directories are not measurements.

## Configuration and environment

| What | Where |
|---|---|
| Server credentials, CPU sets, memory limits | `docker/.env` (from `docker/.env.example`, ignored) |
| Versions, ports, database settings | `docker/docker-compose.yml`, `docker/couchdb.ini` |
| YCSB connection settings | `conf/mongodb.properties`, `conf/couchdb.properties` |
| Benchmark size and steps | `bench/presets/*.toml`, `custom.toml` |
| Operation mix | the YCSB workload files |

`uv run bench setup` creates `docker/.env` with the credentials of
`conf/*.properties` when it is missing. The credentials in `docker/.env` must
match those files. MongoDB reads its credentials only when its volume is
created; changing them later means changing the user in MongoDB or recreating
the volume with `docker compose down -v` in `docker/`, which deletes the data.
Then run `bench setup` again.

The images are pinned: `mongo:7.0.43`, `couchdb:3.5.2`, `postgres:17-alpine` and
`benchmark-client:1`. Each database gets the same CPU set and a 4 GB memory
limit, the client 2 GB, no swap; only the measured database runs. Resource
values come from the process environment, then `docker/.env`, then defaults
computed from what Docker sees. `bench scaling --run` uses the fixed final
profile for its points. The values used are in `meta.txt`. A database cache can
be warm, cold (the database is restarted before measuring) or both;
`drop_caches` also empties the page cache. `meta.txt` records which mode was
used.

MongoDB is pinned to 7.0: MongoDB 8.x refuses to start on Linux kernels 6.19
and newer ([SERVER-121912](https://jira.mongodb.org/browse/SERVER-121912)).

## Tests

```bash
uv run bench test
```

The unit tests check the runner, the analysis, the DBLP conversion and
verification, the final samples, the presets and the YCSB helpers on tiny
hand-written data. They need no Docker and no database. They do not measure
anything.

The YCSB binding tests need Java, Maven and the databases running, and are run
from `YCSB-0.17.0/`:

```bash
mvn test -pl site.ycsb:mongodb-binding,site.ycsb:couchdb-binding -am
```

The benchmark itself is checked by `uv run bench run test`, which runs the
actual chain on reduced data. The test mode includes the noindex and cold
steps; the size presets and the final scaling series do not.

## Limitations

- **One machine, one node.** The benchmark measures a single host and a single
  server process per database. It does not measure replication, sharding or a
  real network.
- **One client thread.** The numbers are latencies of operations run one after
  the other and YCSB throughput at one thread, not behaviour under concurrent
  load.
- **Different clients.** YCSB uses the official core with the MongoDB, CouchDB
  and PostgreNoSQL bindings; CouchDB's binding is new and needs a read before an
  update or delete. DBLP uses `pymongo` and HTTP requests; for CouchDB some
  query work (top lists, co-author counts) runs in the client and is counted.
- **Durability is equal, not free.** MongoDB uses journaled writes and CouchDB
  syncs each write before answering; the comparison pays for durability.
- **CouchDB views.** Views are JavaScript, and a Mango JSON index cannot index
  array elements. CouchDB needs a view for the aggregations; MongoDB and
  PostgreSQL compute them at query time.
- **Index choices.** The query variants are recorded; the report compares each
  database at its best and shows the full-scan variants separately. Disk sizes
  are measured after compaction.
- **Data size.** The scaling series uses a DBLP sample of the stated size; the
  normal run uses the full DBLP file. The full file is 8.7 million publications
  because DBLP `www` records are excluded. One client thread and one node limit
  how far the results generalize.
- **Conditions.** A run must be on AC power with the performance profile for a
  meaningful measurement. The report records the actual conditions.

## Troubleshooting

| Symptom | Cause and action |
|---|---|
| `docker/.env is missing` | Run `uv run bench setup`. |
| `the image benchmark-client:1 is missing` or `YCSB is not built` | Run `uv run bench setup`. |
| `Docker does not answer` | Docker is not installed or not running. Start Docker; on Windows or macOS start Docker Desktop. |
| A container does not start with `cpuset ... invalid` | The CPU sets in `docker/.env` do not exist on this machine. Remove them; the runner computes them. |
| `cpuset` or memory error after moving the repository | The Docker Desktop resource allocation is too small; lower the limits or give Docker Desktop more resources. |
| MongoDB container restarts in a loop | MongoDB 8 on a recent Linux kernel; the pinned image is 7.0.43. |
| CouchDB exits at once with code 1 and no log | A file mounted read-only under `/opt/couchdb`; see `docker/couchdb.ini` and the compose entrypoint. |
| `bench status` says the run has probably stopped | The terminal closed or the machine slept. Start the run again; `bench load` keeps what was loaded. |
| `[READ], Return=NOT_FOUND` for every operation | The database was not loaded before a YCSB run started; use `bench load` or a full run. |
| `bench load` refuses a full target | The target holds a different number of documents. Use `--force` only when you intend to replace it. |
| A script fails in the client after a Windows clone with `\r: command not found` | Line endings. `.gitattributes` keeps LF; clone again. |
| `set it in docker/.env` while starting the stack | The file is missing; `uv run bench setup` creates it. |
| CouchDB verification takes long | On the full data it reads every document. It is expected; the count check uses the manifest. |
