# YCSB Document Database Benchmark

Benchmark of two document databases, **MongoDB** and **CouchDB**, in two parts:

* **Part A — YCSB**: synthetic key-value workloads, with a customized
  **YCSB 0.17.0** (only the core and these two bindings).
* **Part B — DBLP**: the publications of the DBLP bibliography, loaded
  identically into both databases (see [Part B — DBLP](#part-b--dblp)).

---

# Project layout

```text
advanced-databases/
├── docker/
│   ├── docker-compose.yml      # the databases and the benchmark client
│   ├── .env.example            # settings (credentials, CPUs, memory): copy to .env
│   ├── couchdb.ini             # CouchDB settings (shards, no automatic compaction)
│   └── client/Dockerfile       # image of the benchmark client
├── conf/                       # how YCSB connects to each database (client side)
│   ├── mongodb.properties
│   └── couchdb.properties
├── scripts/
│   ├── setup.sh                # start the databases, prepare CouchDB, build YCSB
│   ├── bench.sh                # reset → load → run → export, for every combination
│   ├── reset.sh                # empty the benchmark databases
│   └── start-db.sh             # start one database, stop the other
├── analysis/
│   ├── results.py              # reading/checking of the YCSB JSON exports
│   └── summarize.py            # CSV tables + charts of a benchmark run
├── results/                    # one directory per benchmark run (created by bench.sh)
│   └── dblp/                   # one directory per DBLP pipeline step (load, verify)
├── Makefile                    # make setup, data, load, bench-ycsb, bench-dblp, bench, report, sample, test
├── bench/                      # the runner (both parts): bench.run, part A step, part B queries, report
│   └── tests/
├── dblp/                       # part B: DBLP conversion, sampling, loading and verification
│   └── tests/
├── docs/                       # project notes (état des lieux)
├── requirements.txt            # Python dependencies of dblp/ (pinned)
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
* Part B: Python 3.12 with the packages of `requirements.txt`, in a virtual
  environment (see [Part B — DBLP](#part-b--dblp))
* A bash shell: Linux, macOS, or WSL / Git Bash on Windows

---

# Quick start

With `make` (each target calls the [runner](#runner); `make help` lists them):

```bash
cp docker/.env.example docker/.env   # then set the credentials in it
make setup                           # databases, YCSB, client image, Python environment
make data load                       # DBLP: dblp.xml -> dblp.jsonl, loaded and verified
make sample                          # the whole chain on reduced data (a few minutes)
make bench                           # part A then part B (hours, see Reproducing)
make report                          # tables and charts of the latest runs
```

The full procedure, with the conditions of a measurement, is in
[Reproducing the benchmark](#reproducing-the-benchmark).

With the scripts of part A only, on the host:

```bash
cp docker/.env.example docker/.env     # then set the credentials in it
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

# Reproducing the benchmark

From a fresh clone, on Linux:

1. **Requirements**: Docker with Compose v2, Java 21 and Maven (YCSB is
   built on the host by `scripts/setup.sh`), Python 3.12 with `uv` or the
   `python3-venv` package, `make`. About 40 GB of free disk (DBLP XML and
   JSON Lines 9 GB, MongoDB 3 GB, CouchDB 8 GB of data and up to 16 GB of
   indexes before compaction). The resources in `docker/.env.example` assume
   8 cores / 16 threads and 12 GB of memory: adapt `DB_CPUSET`, `DB_MEMORY`,
   `CLIENT_CPUSET` to the machine (whole physical cores, see
   [Infrastructure](#infrastructure)).
2. **Data**: `dblp.xml.gz` and `dblp.dtd` from <https://dblp.org/xml/>,
   uncompressed into the parent directory of the repository (or set
   `DBLP_DIR`). The counts of `EXPECTED_COUNTS` in `dblp/dblp_to_jsonl.py`
   are those of the dump of 2026-09-26: a newer dump needs its own.
3. **Settings**: `cp docker/.env.example docker/.env`, then the credentials
   (the same as in `conf/*.properties`).
4. **Setup and data** (about an hour, once):

   ```bash
   make setup        # databases, YCSB, client image, .venv
   make data         # dblp.xml -> dblp.jsonl (~8 min)
   make load         # both databases (~30 min) and verification (~10 min)
   make sample       # check of the whole chain on reduced data (~10 min)
   ```

5. **Conditions of a measurement**: AC power, `powerprofilesctl set
   performance`, other applications closed; for cold starts from the disk,
   the sudo rule of [Cold and warm cache](#cold-and-warm-cache). The runner
   checks the power state and writes it in `meta.txt`
   (`measurement_conditions=ok`, or what is wrong).
6. **Measurements** (hours: run them overnight, or one part at a time):

   ```bash
   make bench-ycsb                                  # ~3 h with the defaults
   make bench-dblp ARGS="--drop-caches"             # ~5-6 h with the defaults
   make report                                      # report/ of both runs
   ```

   With the defaults, part B spends most of its time in CouchDB: scans
   without index (~4.5 min each) and view builds (~1.5 h). Every option of
   [the runner](#runner) can be passed in `ARGS`.
7. **Results**: commit `results/<date>_ycsb/` and `results/<date>_dblp/`
   (their `report/` included); `meta.txt` holds everything needed to
   interpret them.

---

# Configuration

| What | Where |
|---|---|
| Server credentials, CPU sets, memory limits | `docker/.env` (from `docker/.env.example`, ignored by git) |
| Versions, ports, database settings | `docker/docker-compose.yml`, `docker/couchdb.ini` (see [Infrastructure](#infrastructure)) |
| Client connection (URL, credentials, database) | `conf/mongodb.properties`, `conf/couchdb.properties` |
| Size of the benchmark | `scripts/bench.sh` options |
| Operation mix | workload files |

The credentials of `docker/.env` must be those of `conf/*.properties`. MongoDB
only reads them when its volume is created: to change them afterwards, change
the user in MongoDB, or recreate the volume (`docker compose down -v` in
`docker/` **deletes the data**; `scripts/setup.sh` starts the stack again).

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
| One database at a time | `scripts/start-db.sh mongodb` or `couchdb` | both databases have the same CPUs |
| Ports | published on `127.0.0.1` only | they were published on every interface, with the default credentials |
| Credentials | `docker/.env` | no credentials in the compose file |
| Shutdown | `stop_grace_period: 1m` | clean shutdowns when a container is restarted for a cold-cache measurement |

The CPU sets and memory limits can be changed in `docker/.env`. On another
machine, give each container whole physical cores (`lscpu -e=CPU,CORE` lists
the threads of each core) and leave some to the system.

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
| Image | `benchmark-client:1`: Ubuntu 24.04, OpenJDK 21.0.12.1 (the Java of the host) and Maven 3.8.7, Python 3.12 with `requirements.txt`, git, and `mongosh`, `mongoimport`, `mongoexport` copied from the pinned `mongo` image |
| Files | the repository at `/bench` (working directory), `DBLP_DIR` at `/dblp`, a volume for the Maven cache |
| User | uid 1000 (`CLIENT_UID`), so that the files it writes belong to the host user |
| Environment | the credentials of `docker/.env`; `COUCHDB_URL=http://couchdb:5984`, `MONGO_HOST=mongodb:27017`, `MONGO_TOOLS=local` (the MongoDB tools of the image, not `docker run`) |

The profile `client` keeps it out of `docker compose up`. For example:

```bash
docker compose -f docker/docker-compose.yml run --rm client pytest dblp/tests
docker compose -f docker/docker-compose.yml run --rm client python dblp/verify_load.py
```

YCSB runs in it as well, with the host names of the network instead of
`localhost`: the [runner](#runner) does it for part A. `scripts/bench.sh`
still runs on the host (it uses `docker compose exec` and `localhost`).

**Power.** Before measuring: AC power and `powerprofilesctl set performance`.
The state is recorded in every `meta.txt` of part B (`power_ac`,
`power_profile`, `cpu_governor`, `cpu_epp`), but not controlled. In the client
the platform profile reads `unknown` (Docker hides `/sys/firmware`).

**Checked after the change** (2026-09-27): limits applied (`docker inspect`);
MongoDB sees 4 cores, a 4096 MB limit and a 1.5 GB cache; only 4 Erlang
schedulers of CouchDB did any work; new CouchDB databases get `n=1, q=2`; the
compaction daemon queued 4 jobs and started none; data intact;
`scripts/bench.sh` on the host, YCSB and `verify_load.py` in the client all
succeed.

---

# Runner

`bench.run` runs a whole benchmark with one command, for either part, with
the same infrastructure, resources and metadata (`make` calls it):

```bash
docker compose -f docker/docker-compose.yml build client   # once, and after a change of requirements.txt
.venv/bin/python -m bench.run load                         # DBLP data in both databases, if missing (make load)
.venv/bin/python -m bench.run ycsb                         # part A (make bench-ycsb)
.venv/bin/python -m bench.run dblp                         # part B (make bench-dblp)
.venv/bin/python -m bench.run report [RUN...]              # statistics and charts (make report)
```

`bench.run load` loads the DBLP data into a database only if it does not
hold it yet, then verifies both loads; it refuses to replace a target that
holds other documents without `--force` (a sample target is simply replaced).

It runs on the host, from the root of the repository (with `docker/.env` in
place), and drives the infrastructure: only the measured database runs
(`scripts/start-db.sh`), and it records the metadata of the machine and of
the containers. The measurements run in the [benchmark client](#benchmark-client)
(`docker compose run --rm client python -m bench.ycsb|bench.dblp_workload ...`).
Both databases always get the same parameters.

Each run writes `results/<date>_<part>/`:

| File | Content |
|---|---|
| `meta.txt` | date, parameters, git commit, machine, **power state** and `measurement_conditions` (`ok`, or what is wrong: not on AC power, profile other than `performance`), images, CPU sets and memory of the containers, Java of the client; `key=value` like `scripts/bench.sh` |
| `results.csv` | every measured value, in the format common to both parts (below) |
| `run.log` | the output of the run |
| `ycsb/` | part A: YCSB exports and logs, in the layout of `scripts/bench.sh` (`analysis/summarize.py results/<run>/ycsb` works on it); cold-cache exports are `load-cold-<rep>`, `run-cold-<rep>` |
| `params.json`, `plans-<database>.json`, `ingest-<database>/` | part B: query parameters and expected results, query plans, loads |
| `report/` | written by `bench.run report`: `summary.csv`, `report.md`, charts |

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

`bench.run ycsb` does what `scripts/bench.sh` does, with the same YCSB
bindings, settings (`conf/*.properties`) and measurements: for each
repetition, each database and each workload, the database is emptied,
loaded (every insert must succeed) and benchmarked; failed operations are
reported, not fatal. The order of the databases alternates between
repetitions. Differences with `scripts/bench.sh`, which still works on the
host: YCSB runs in the client (it reaches the databases by their names on
the Docker network, through a properties file that only replaces the host
names), only the measured database runs, and the measurements also go to
`results.csv`.

| Option | Default |
|---|---|
| `--databases` | `mongodb,couchdb` |
| `--workloads` | `workloada` to `workloadf` |
| `--records`, `--operations`, `--threads` | 100,000, 100,000, 1 |
| `--repetitions` | 3 (each is a load and a run of every workload: about 5 minutes per CouchDB load) |
| `--cache` | `warm` (run right after the load); `cold` (the database is restarted between load and run); `both` (see [Cold and warm cache](#cold-and-warm-cache)) |
| `--drop-caches` | off: with `cold`, also empty the page cache of the host (sudo) |
| `--sample` | off: 10,000 records and operations, 1 repetition (explicit options win) |
| `--output` | `results/<date>_ycsb` |

## Part B in the runner: queries, indexes, writes

`bench.run dblp` computes the query parameters, then, for each database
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

| Option | Default |
|---|---|
| `--databases` | `mongodb,couchdb` |
| `--jsonl`, `--target` | `$DBLP_DIR/dblp.jsonl`, database `dblp` |
| `--steps`, `--queries` | `prepare,noindex,build,index,cold`, all |
| `--repetitions`, `--warmup` | 10, 1 |
| `--scan-params`, `--scan-repetitions` | 3, 3 |
| `--write-repetitions`, `--write-batch` | 10, 1,000 |
| `--cold-repetitions` | 3 (restarts before each series) |
| `--drop-caches` | off: also empty the page cache of the host before each cold series (sudo) |
| `--no-compact` | off: measure the disk without compacting first |
| `--sample [N]` | off: the random sample of N documents (100,000), database `dblp_sample`, repetitions 3, scans 1 × 1, writes 3, cold 1 |
| `--seed` | 415 |
| `--ingest` | off: empty the target and load the whole file again, timed (`ingest` rows) |
| `--output` | `results/<date>_dblp` (development runs: `results/dev-...`, ignored by git) |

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
* **The page cache of the host** keeps the files of a stopped container (it
  is not freed with the container). Without `--drop-caches`, "cold" means
  "database caches empty, files possibly still in memory". With it, the
  runner also empties the page cache (`sync`, then `3` written to
  `/proc/sys/vm/drop_caches` through `sudo -n tee`) after stopping the
  database: a cold start from the disk. It needs a sudo rule, checked
  before the run starts:

  ```bash
  echo "$(id -un) ALL=(root) NOPASSWD: /usr/bin/tee /proc/sys/vm/drop_caches" \
    | sudo tee /etc/sudoers.d/bench && sudo chmod 440 /etc/sudoers.d/bench
  ```

  `meta.txt` records which kind of cold start a run used (`drop_caches`).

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

`bench.run report [RUN...]` (`make report`; by default the latest YCSB and
DBLP runs) writes `<run>/report/`:

* `summary.csv`: for every (database, workload, variant, phase, operation,
  cache, metric), the number of values, **median, p95** (linear
  interpolation between ranks), **min, max**, mean and standard deviation.
  YCSB: over the repetitions (each value is the summary YCSB computed for one
  run); DBLP queries: over every execution (all parameters, all
  repetitions).
* `report.md`: the tables of the run (YCSB throughput and latencies, DBLP
  query latencies warm and cold, index builds, disk usage, writes), with
  the conditions of the run (date, commit, `measurement_conditions`...).
* Charts, MongoDB in blue and CouchDB in orange everywhere (a pair validated
  for colour-vision deficiencies): `ycsb_throughput_run.png`,
  `ycsb_throughput_load.png`, `ycsb_latency_p95.png`,
  `dblp_query_latency.png` (median and min–p95 per query and variant, log
  scale: the latencies span from 0.3 ms to minutes), `dblp_cold_warm.png`,
  `dblp_indexes.png` (build time and size), `dblp_writes.png` (with the
  index refresh of CouchDB stacked on its writes).

## Quick runs (`--sample`)

`make sample` runs the whole chain on reduced data in a few minutes, into
`results/dev-...` (ignored by git), and reports it:

```bash
.venv/bin/python -m bench.run load --sample            # random sample of 100,000 documents, loaded and verified
.venv/bin/python -m bench.run ycsb --sample            # 10,000 records and operations, 1 repetition
.venv/bin/python -m bench.run dblp --sample            # every step, fewer repetitions
```

The sample is drawn by `dblp/sample_jsonl.py --size N` (seed 415) into
`dblp-random-N.jsonl`, with a manifest: unlike `--limit` of the converter,
it keeps the proportions of the complete file.

### Validation on the complete data (2026-09-27, not official)

`bench.run dblp` was run on the 8,777,600 documents with 2 repetitions,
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

## Setup

**Data.** `dblp.xml` and `dblp.dtd` stay **outside the repository**, in
`DBLP_DIR`: by default the parent directory of the repository (resolved from
the location of the scripts, not from the current directory). The scripts
never copy, move or modify them; the generated files (3.9 GB) are
written next to them.

**Python environment** (Python 3.12, packages pinned in `requirements.txt`):

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
# or, if the python3-venv package is installed:
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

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

In the benchmark client, all of them are set by `docker-compose.yml`: the
scripts run there as they are, e.g. `docker compose -f docker/docker-compose.yml
run --rm client python dblp/verify_load.py`.

The credential variables have the names used in `docker/docker-compose.yml`,
so that a future `.env` file can serve both. Until then, they can be taken
from the running containers, without writing them anywhere:

```bash
set -a; eval "$(docker inspect benchmark-mongodb benchmark-couchdb \
  --format '{{range .Config.Env}}{{println .}}{{end}}' \
  | grep -E '^(MONGO_INITDB_ROOT_USERNAME|MONGO_INITDB_ROOT_PASSWORD|COUCHDB_USER|COUCHDB_PASSWORD)=')"; set +a
```

## Running the pipeline

```bash
.venv/bin/python dblp/dblp_to_jsonl.py      # dblp.xml → dblp.jsonl + manifest (~8 min)
scripts/setup.sh --skip-build               # start the databases
.venv/bin/python dblp/load_mongodb.py       # → MongoDB dblp.publications
.venv/bin/python dblp/load_couchdb.py       # → CouchDB dblp (n=1, q=2)
.venv/bin/python dblp/verify_load.py        # counts + 1,000 documents compared
```

Every script has a `--help`. To check the whole chain in a minute first, on
the first 100,000 publications and in separate databases:

```bash
.venv/bin/python dblp/dblp_to_jsonl.py --limit 100000     # → dblp-sample-100000.jsonl
.venv/bin/python dblp/load_mongodb.py --jsonl ../dblp-sample-100000.jsonl --database dblp_sample
.venv/bin/python dblp/load_couchdb.py --jsonl ../dblp-sample-100000.jsonl --database dblp_sample
.venv/bin/python dblp/verify_load.py  --jsonl ../dblp-sample-100000.jsonl \
    --mongo-database dblp_sample --couchdb-database dblp_sample
```

The first publications of `dblp.xml` are not a representative sample (they
are mostly encyclopedia entries and data sets): `--limit` checks that the
pipeline works, it does not produce a benchmark sample.

No script deletes data unless asked: `load_mongodb.py` refuses a non-empty
collection without `--drop`, `load_couchdb.py` an existing database without
`--recreate`, and the converter an existing output without `--force`.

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
  year that is not an integer. The counts of a complete conversion must match
  the inventory of the dump (`EXPECTED_COUNTS` in `dblp_to_jsonl.py`, for the
  dump of 2026-09-26: 4,461,976 articles, 3,972,553 inproceedings, 157,236
  phdthesis, 71,215 incollection, 65,566 proceedings, 27,382 data, 21,645
  books, 27 mastersthesis, **8,777,600 publications**). A new dump means a
  new inventory.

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
| `meta.txt` | parameters, versions, git commit, machine and **power state** (AC adapter, platform profile, CPU governor), in the `key=value` format of `scripts/bench.sh` |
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

With the databases running (`scripts/setup.sh`), from `YCSB-0.17.0/`:

```bash
mvn test -pl site.ycsb:mongodb-binding,site.ycsb:couchdb-binding -am
```

The tests use a separate `ycsb_test` database and read their connection
settings from `conf/`. They are skipped when a database is not running.

The tests of the runner and of part B need no database (part B runs on a
small hand-written XML file, `dblp/tests/data/mini.xml`, with its own DTD,
and on small JSON Lines files written by the tests):

```bash
make test            # or: .venv/bin/pytest bench/tests dblp/tests
```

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
| CouchDB container exits at once, code 1, no log | a file mounted read-only under `/opt/couchdb`, see [Infrastructure](#infrastructure) |
| `set it in docker/.env` when starting the stack | `docker/.env` is missing: `cp docker/.env.example docker/.env` and set the credentials |
