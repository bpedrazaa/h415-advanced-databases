# MongoDB vs CouchDB: run 2026-11-28_21-12-13

custom mode · started 2026-11-28 21:12 · YCSB + DBLP · YCSB 100,000 records, 100,000 operations, 3 repetitions · DBLP 100,000 documents, 3 repetitions

## ! Usable for the report: yes, with reservations

* DBLP: a random sample of 100,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 1,934 ops/s | 276 ops/s | MongoDB, 7.0× higher | clear (3 vs 3 measurements, ranges apart) |
| Workload C: 100% reads | 5,185 ops/s | 882 ops/s | MongoDB, 5.9× higher | clear (3 vs 3 measurements, ranges apart) |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 100,000 records (every load of the run) | 1,561 ops/s | 249 ops/s | MongoDB, 6.3× higher | clear (6 vs 6 measurements, ranges apart) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| point_read: the document with a given key | 398 µs (primary) | 2.0 ms (primary) | MongoDB, 5.0× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 423 µs (index) | 2.9 ms (view) | MongoDB, 6.8× faster | clear (20/20 parameters) |
| year_type_filter: the publications of a type between two years | 2.4 ms (index) | 46.1 ms (mango) | MongoDB, 19× faster | clear (20/20 parameters) |
| per_year: number of publications per year | 96.4 ms (index) | 20.2 ms (view) | CouchDB, 4.8× faster | clear (3 vs 3 measurements, ranges apart) |
| top_venues: the 20 venues with most publications | 179 ms (index) | 510 ms (view) | MongoDB, 2.9× faster | clear (3 vs 3 measurements, ranges apart) |
| top_authors: the 20 authors with most publications | 624 ms (index) | 6.4 s (view) | MongoDB, 10× faster | clear (3 vs 3 measurements, ranges apart) |
| coauthors: the co-authors of an author | 585 µs (index) | 2.9 ms (view) | MongoDB, 5.0× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---:|
| Build every secondary index (one after the other) | 0.9 s (3 indexes) | 1 min 03 s (5 indexes) | MongoDB, 67× faster | – |
| Disk after compaction: the data | 26.91 MB | 73.19 MB | MongoDB, 2.7× smaller | – |
| Disk after compaction: data + indexes | 33.39 MB | 221.31 MB | MongoDB, 6.6× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000 documents | 26.0 ms | 978 ms (write + view refresh) | MongoDB, 38× faster | clear (3 vs 3 measurements, ranges apart) |
| Update 1,000 documents | 55.4 ms | 978 ms (write + view refresh) | MongoDB, 18× faster | clear (3 vs 3 measurements, ranges apart) |
| Delete 1,000 documents | 27.5 ms | 779 ms (write + view refresh) | MongoDB, 28× faster | clear (3 vs 3 measurements, ranges apart) |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on both workloads (5.9× to 7.0×).
* Insert 100,000 records (every load of the run): MongoDB 1,561 ops/s, CouchDB 249 ops/s (MongoDB, 6.3× higher).
* DBLP queries with indexes: MongoDB is faster on 6 of 7 queries (2.9× to 19×); CouchDB is faster on per_year (4.8×).
* Build every secondary index (one after the other): MongoDB 0.9 s, CouchDB 1 min 03 s (MongoDB, 67× faster).
* Disk after compaction: the data: MongoDB 26.91 MB, CouchDB 73.19 MB (MongoDB, 2.7× smaller).
* Disk after compaction: data + indexes: MongoDB 33.39 MB, CouchDB 221.31 MB (MongoDB, 6.6× smaller).
* DBLP writes with the indexes: MongoDB is faster on all 3 operations (18× to 38×).

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 1,934 [1,825 – 2,092] | 276 [273 – 284] |
| Workload C | 5,185 [5,125 – 5,359] | 882 [881 – 899] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 1,566 [1,557 – 1,585] | 250 [249 – 252] |
| Workload C | 1,553 [1,467 – 1,565] | 248 [246 – 250] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 |
|---|---|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 238 | 368 | 739 | 1,438 | 2,031 | 2,927 |
| Workload A | UPDATE | 780 | 1,019 | 10,735 | 5,756 | 8,431 | 12,263 |
| Workload C | READ | 187 | 306 | 644 | 1,125 | 1,488 | 2,369 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 300 | 398 µs | 532 µs | 280 µs | 1.0 ms |
| point_read | CouchDB | primary | 300 | 2.0 ms | 2.8 ms | 1.7 ms | 5.0 ms |
| author_search | MongoDB | index | 60 | 423 µs | 579 µs | 351 µs | 676 µs |
| author_search | CouchDB | view | 60 | 2.9 ms | 3.9 ms | 2.4 ms | 4.5 ms |
| year_type_filter | MongoDB | index | 60 | 2.4 ms | 26.8 ms | 1.3 ms | 34.0 ms |
| year_type_filter | CouchDB | mango | 60 | 46.1 ms | 749 ms | 18.6 ms | 862 ms |
| year_type_filter | CouchDB | view | 60 | 48.3 ms | 761 ms | 17.5 ms | 856 ms |
| per_year | MongoDB | index | 3 | 96.4 ms | 98.6 ms | 94.1 ms | 98.8 ms |
| per_year | CouchDB | view | 3 | 20.2 ms | 21.8 ms | 20.0 ms | 22.0 ms |
| top_venues | MongoDB | index | 3 | 179 ms | 184 ms | 176 ms | 184 ms |
| top_venues | CouchDB | view | 3 | 510 ms | 515 ms | 453 ms | 515 ms |
| top_authors | MongoDB | index | 3 | 624 ms | 628 ms | 619 ms | 628 ms |
| top_authors | CouchDB | view | 3 | 6.4 s | 6.4 s | 6.4 s | 6.4 s |
| coauthors | MongoDB | index | 60 | 585 µs | 860 µs | 490 µs | 906 µs |
| coauthors | CouchDB | view | 60 | 2.9 ms | 5.0 ms | 2.4 ms | 6.7 ms |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 18.6 s | 71.05 MB | 71.06 MB |
| type_year | CouchDB | mango | 7.5 s | 21.83 MB | 21.83 MB |
| type_year | CouchDB | view | 13.3 s | 18.89 MB | 18.89 MB |
| venue | CouchDB | view | 11.5 s | 17.84 MB | 17.84 MB |
| year | CouchDB | view | 12.3 s | 18.44 MB | 18.44 MB |
| author | MongoDB | author_1 | 0.6 s | 5.19 MB | 5.19 MB |
| type_year | MongoDB | type_1_year_1 | 0.2 s | 720.90 kB | 720.90 kB |
| year | MongoDB | year_1 | 0.2 s | 565.25 kB | 565.25 kB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 26.91 MB | _id 2.24 MB, data 24.67 MB |
| MongoDB | data + indexes | 33.39 MB | _id 2.24 MB, author (author_1) 5.19 MB, data 24.67 MB, type_year (type_1_year_1) 720.90 kB, year (year_1) 565.25 kB |
| CouchDB | data only | 73.19 MB | data 73.19 MB |
| CouchDB | data + indexes | 221.31 MB | author (view) 71.06 MB, data 73.25 MB, type_year (mango) 21.83 MB, type_year (view) 18.89 MB, venue (view) 17.84 MB, year (view) 18.44 MB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 26.0 ms | 55.4 ms | 27.5 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 95.2 ms + 885 ms refresh | 332 ms + 656 ms refresh | 302 ms + 491 ms refresh |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-11-28T21:12:13+01:00 | 2026-11-28T22:27:34+01:00 |
| part | ycsb | dblp |
| mode | custom | custom |
| config | bench/presets/sizes/100k.toml | bench/presets/sizes/100k.toml |
| databases | mongodb couchdb | mongodb couchdb |
| workloads | workloada workloadc |  |
| records | 100000 |  |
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
| jsonl |  | dblp-random-100000.jsonl |
| jsonl_sha256 |  | 14c697e74e8fc7c5c6db2ead8309831fd1983465e06dcb0c523222eb92c17fc6 |
| documents |  | 100000 |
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
* `2026-11-28_21-12-13.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-11-28_21-12-13_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
