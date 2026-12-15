# MongoDB vs CouchDB: run 2026-11-28_22-30-30

custom mode · started 2026-11-28 22:30 · YCSB + DBLP · YCSB 1,000,000 records, 100,000 operations, 3 repetitions · DBLP 1,000,000 documents, 3 repetitions

## ! Usable for the report: yes, with reservations

* DBLP: a random sample of 1,000,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 1,132 ops/s | 237 ops/s | MongoDB, 4.8× higher | clear (3 vs 3 measurements, ranges apart) |
| Workload C: 100% reads | 4,592 ops/s | 758 ops/s | MongoDB, 6.1× higher | clear (3 vs 3 measurements, ranges apart) |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000,000 records (every load of the run) | 1,058 ops/s | 196 ops/s | MongoDB, 5.4× higher | clear (6 vs 6 measurements, ranges apart) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| point_read: the document with a given key | 385 µs (primary) | 1.9 ms (primary) | MongoDB, 5.0× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 526 µs (index) | 3.7 ms (view) | MongoDB, 6.9× faster | clear (20/20 parameters) |
| year_type_filter: the publications of a type between two years | 3.5 ms (index) | 63.8 ms (view) | MongoDB, 18× faster | clear (20/20 parameters) |
| per_year: number of publications per year | 1.0 s (index) | 36.1 ms (view) | CouchDB, 28× faster | clear (3 vs 3 measurements, ranges apart) |
| top_venues: the 20 venues with most publications | 1.7 s (index) | 1.4 s (view) | CouchDB, 1.2× faster | clear (3 vs 3 measurements, ranges apart) |
| top_authors: the 20 authors with most publications | 10.6 s (index) | 42.9 s (view) | MongoDB, 4.0× faster | clear (3 vs 3 measurements, ranges apart) |
| coauthors: the co-authors of an author | 824 µs (index) | 3.8 ms (view) | MongoDB, 4.6× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---:|
| Build every secondary index (one after the other) | 10.6 s (3 indexes) | 11 min 54 s (5 indexes) | MongoDB, 68× faster | – |
| Disk after compaction: the data | 247.36 MB | 738.52 MB | MongoDB, 3.0× smaller | – |
| Disk after compaction: data + indexes | 301.32 MB | 2.15 GB | MongoDB, 7.1× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000 documents | 31.6 ms | 1.2 s (write + view refresh) | MongoDB, 38× faster | clear (3 vs 3 measurements, ranges apart) |
| Update 1,000 documents | 56.5 ms | 1.1 s (write + view refresh) | MongoDB, 20× faster | clear (3 vs 3 measurements, ranges apart) |
| Delete 1,000 documents | 31.8 ms | 1.0 s (write + view refresh) | MongoDB, 32× faster | clear (3 vs 3 measurements, ranges apart) |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on both workloads (4.8× to 6.1×).
* Insert 1,000,000 records (every load of the run): MongoDB 1,058 ops/s, CouchDB 196 ops/s (MongoDB, 5.4× higher).
* DBLP queries with indexes: MongoDB is faster on 5 of 7 queries (4.0× to 18×); CouchDB is faster on top_venues, per_year (1.2× to 28×).
* Build every secondary index (one after the other): MongoDB 10.6 s, CouchDB 11 min 54 s (MongoDB, 68× faster).
* Disk after compaction: the data: MongoDB 247.36 MB, CouchDB 738.52 MB (MongoDB, 3.0× smaller).
* Disk after compaction: data + indexes: MongoDB 301.32 MB, CouchDB 2.15 GB (MongoDB, 7.1× smaller).
* DBLP writes with the indexes: MongoDB is faster on all 3 operations (20× to 38×).

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 1,132 [1,096 – 1,675] | 237 [224 – 237] |
| Workload C | 4,592 [4,545 – 5,644] | 758 [734 – 765] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 1,079 [1,036 – 1,531] | 198 [195 – 214] |
| Workload C | 1,036 [1,024 – 1,367] | 194 [194 – 206] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 |
|---|---|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 291 | 479 | 991 | 1,730 | 2,523 | 4,407 |
| Workload A | UPDATE | 1,453 | 6,007 | 11,255 | 6,751 | 9,703 | 22,847 |
| Workload C | READ | 211 | 356 | 811 | 1,309 | 1,947 | 3,185 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 300 | 385 µs | 703 µs | 273 µs | 958 µs |
| point_read | CouchDB | primary | 300 | 1.9 ms | 2.6 ms | 1.6 ms | 3.9 ms |
| author_search | MongoDB | index | 60 | 526 µs | 1.2 ms | 393 µs | 1.6 ms |
| author_search | CouchDB | view | 60 | 3.7 ms | 20.8 ms | 2.6 ms | 26.6 ms |
| year_type_filter | MongoDB | index | 60 | 3.5 ms | 19.0 ms | 1.6 ms | 41.5 ms |
| year_type_filter | CouchDB | mango | 60 | 70.8 ms | 537 ms | 19.9 ms | 1.2 s |
| year_type_filter | CouchDB | view | 60 | 63.8 ms | 521 ms | 18.0 ms | 1.2 s |
| per_year | MongoDB | index | 3 | 1.0 s | 1.1 s | 1.0 s | 1.1 s |
| per_year | CouchDB | view | 3 | 36.1 ms | 42.1 ms | 34.8 ms | 42.8 ms |
| top_venues | MongoDB | index | 3 | 1.7 s | 1.7 s | 1.6 s | 1.7 s |
| top_venues | CouchDB | view | 3 | 1.4 s | 1.5 s | 1.4 s | 1.5 s |
| top_authors | MongoDB | index | 3 | 10.6 s | 10.7 s | 10.6 s | 10.7 s |
| top_authors | CouchDB | view | 3 | 42.9 s | 43.0 s | 42.6 s | 43.1 s |
| coauthors | MongoDB | index | 60 | 824 µs | 2.3 ms | 557 µs | 2.8 ms |
| coauthors | CouchDB | view | 60 | 3.8 ms | 18.5 ms | 2.6 ms | 23.6 ms |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 231.9 s | 669.75 MB | 669.77 MB |
| type_year | CouchDB | mango | 78.9 s | 234.19 MB | 234.21 MB |
| type_year | CouchDB | view | 148.6 s | 177.34 MB | 177.34 MB |
| venue | CouchDB | view | 114.9 s | 153.63 MB | 153.63 MB |
| year | CouchDB | view | 140.0 s | 174.28 MB | 174.29 MB |
| author | MongoDB | author_1 | 6.7 s | 42.43 MB | 42.43 MB |
| type_year | MongoDB | type_1_year_1 | 2.0 s | 5.94 MB | 5.94 MB |
| year | MongoDB | year_1 | 1.8 s | 5.58 MB | 5.58 MB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 247.36 MB | _id 21.84 MB, data 225.52 MB |
| MongoDB | data + indexes | 301.32 MB | _id 21.84 MB, author (author_1) 42.43 MB, data 225.52 MB, type_year (type_1_year_1) 5.94 MB, year (year_1) 5.58 MB |
| CouchDB | data only | 738.52 MB | data 738.52 MB |
| CouchDB | data + indexes | 2.15 GB | author (view) 669.77 MB, data 738.58 MB, type_year (mango) 234.21 MB, type_year (view) 177.34 MB, venue (view) 153.63 MB, year (view) 174.29 MB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 31.6 ms | 56.5 ms | 31.8 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 105 ms + 1.1 s refresh | 343 ms + 757 ms refresh | 316 ms + 707 ms refresh |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-11-28T22:30:30+01:00 | 2026-11-29T08:56:38+01:00 |
| part | ycsb | dblp |
| mode | custom | custom |
| config | bench/presets/sizes/1m.toml | bench/presets/sizes/1m.toml |
| databases | mongodb couchdb | mongodb couchdb |
| workloads | workloada workloadc |  |
| records | 1000000 |  |
| operations | 100000 |  |
| threads | 1 |  |
| repetitions | 3 | 3 |
| cache | warm |  |
| drop_caches | False | False |
| git_commit | 3501eca | 3501eca |
| git_dirty | no | no |
| python_version | 3.12.3 | 3.12.3 |
| kernel | Linux 7.2.15-76070215-generic | Linux 7.2.15-76070215-generic |
| cpu | Intel(R) Core(TM) i5-8300H CPU @ 2.30GHz | Intel(R) Core(TM) i5-8300H CPU @ 2.30GHz |
| cpu_count | 8 | 8 |
| cpus_available | 8 | 8 |
| memory_limit | max | max |
| power_ac | yes | yes |
| power_profile | unknown | unknown |
| cpu_governor | performance | performance |
| cpu_epp | performance | performance |
| measurement_conditions | ok | ok |
| mongodb_image | mongo:7.0.43@sha256:9854f7139445d766a9523571d6f047530c45547460ffcf8259eb2bf4264632ca | mongo:7.0.43@sha256:9854f7139445d766a9523571d6f047530c45547460ffcf8259eb2bf4264632ca |
| mongodb_cpuset | 4-5 | 4-5 |
| mongodb_memory_bytes | 4294967296 | 4294967296 |
| couchdb_image | couchdb:3.5.2@sha256:8cf5f8442585c346d2717ff0ad95605731d2f19f67b8367840baa8d3b24ebc31 | couchdb:3.5.2@sha256:8cf5f8442585c346d2717ff0ad95605731d2f19f67b8367840baa8d3b24ebc31 |
| couchdb_cpuset | 4-5 | 4-5 |
| couchdb_memory_bytes | 4294967296 | 4294967296 |
| client_image | sha256:bbcd1a232d29efa3e85bc58c3524b8d1da3224ca2801bf4d8d48d661249cebef | sha256:bbcd1a232d29efa3e85bc58c3524b8d1da3224ca2801bf4d8d48d661249cebef |
| client_cpuset | 6-7 | 6-7 |
| client_memory | 2048m | 2048m |
| java_version | openjdk version "21.0.12.1" 2026-08-18 LTS | openjdk version "21.0.12.1" 2026-08-18 LTS |
| jsonl |  | dblp-random-1000000.jsonl |
| jsonl_sha256 |  | a9ac0990b7acf30ac9f331129e74abab7dbcdd319e56426e0e4fefcfa0e1f24b |
| documents |  | 1000000 |
| target |  | dblp_sample |
| dataset |  | sample |
| queries |  | all |
| steps |  | prepare build index |
| warmup |  | 1 |
| scan_params |  | 3 |
| scan_repetitions |  | 3 |
| write_repetitions |  | 3 |
| write_batch |  | 1000 |
| cold_repetitions |  | 3 |
| compaction |  | False |
| ingest |  | False |
| seed |  | 415 |

## How to read this report

* **Median**: the middle value of the measurements: half are below, half above. The value to compare: one slow measurement does not move it, unlike the mean.
* **p95**: 95% of the measurements are below it: the slow case.
* **[min – max]**: the spread of the repetitions.
* **Better**: the database with the better median (higher throughput, shorter time, smaller size) and by how much: the larger median divided by the smaller one. Below 5% the two are reported as about equal.
* **Consistency**: whether the better database is better measurement by measurement, not only on the median. A DBLP query run with many parameters (20 authors, 100 keys...) is compared parameter by parameter, each by its median over the repetitions: "20/20 parameters" means the same database won for each. Otherwise (YCSB, aggregations) the repetitions are compared: "ranges apart" means every measurement of one database beats every measurement of the other. clear: always the same winner; mostly: at least 80% of the parameters; uncertain: less, or overlapping ranges: no conclusion; single measurement: nothing to compare, more repetitions are needed.
* **With indexes**: each database at its best: for a DBLP query, the fastest of the variants it was measured with (in brackets), among: index (MongoDB secondary indexes), mango (CouchDB Mango query with a JSON index), view (CouchDB MapReduce view), primary (the _id index, both). The time to build those indexes and their size are in "what the indexes cost": put them next to the query times.
* **Without secondary indexes**: noindex: both databases read every document. It shows what an index brings more than it compares the databases.
* **Cold cache**: right after a restart of the database: its own caches are empty; the operating system may still hold the files in memory unless drop_caches is set.
* **Writes**: CouchDB updates its views when they are next read, MongoDB its indexes during the write: for CouchDB, the time of the write and of the view refresh are added.
* **YCSB**: one client thread: the throughput is about the inverse of the latency of one operation. Each workload starts from a freshly loaded database.

Rules:

1. Compare only numbers of the same run: same machine, same settings.
2. A difference smaller than the spread between repetitions (consistency uncertain) is not a difference.
3. Put each query time next to the cost of its index (build time, disk, writes).
4. Say what was not measured: one client thread, one machine, one node.

## Files and deeper analyses

* `report.html`: this report
* `report.md`: the same in Markdown, charts in charts/
* `2026-11-28_22-30-30.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-11-28_22-30-30_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
