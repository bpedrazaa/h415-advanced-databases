# MongoDB vs CouchDB: run 2026-12-01_02-18-52

custom mode · started 2026-12-01 02:18 · YCSB + DBLP · YCSB 100,000 records, 100,000 operations, 3 repetitions · DBLP 100,000 documents, 3 repetitions

## ! Usable for the report: yes, with reservations

* the code had uncommitted changes (git_dirty=yes): the exact code measured cannot be found again
* DBLP: a random sample of 100,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 2,412 ops/s | 256 ops/s | MongoDB, 9.4× higher | clear (3 vs 3 measurements, ranges apart) |
| Workload C: 100% reads | 4,667 ops/s | 780 ops/s | MongoDB, 6.0× higher | clear (3 vs 3 measurements, ranges apart) |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 100,000 records (every load of the run) | 1,370 ops/s | 230 ops/s | MongoDB, 6.0× higher | clear (6 vs 6 measurements, ranges apart) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| point_read: the document with a given key | 316 µs (primary) | 1.5 ms (primary) | MongoDB, 4.9× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 352 µs (index) | 2.5 ms (view) | MongoDB, 7.1× faster | clear (20/20 parameters) |
| year_type_filter: the publications of a type between two years | 1.4 ms (index) | 71.3 ms (view) | MongoDB, 51× faster | clear (20/20 parameters) |
| per_year: number of publications per year | 34.5 ms (index) | 37.8 ms (view) | MongoDB, 1.1× faster | clear (3 vs 3 measurements, ranges apart) |
| top_venues: the 20 venues with most publications | 64.4 ms (index) | 408 ms (view) | MongoDB, 6.3× faster | clear (3 vs 3 measurements, ranges apart) |
| top_authors: the 20 authors with most publications | 270 ms (index) | 5.1 s (view) | MongoDB, 19× faster | clear (3 vs 3 measurements, ranges apart) |
| coauthors: the co-authors of an author | 468 µs (index) | 2.5 ms (view) | MongoDB, 5.3× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---:|
| Build every secondary index (one after the other) | 0.4 s (3 indexes) | 51.1 s (5 indexes) | MongoDB, 136× faster | – |
| Disk after compaction: the data | 26.51 MB | 73.18 MB | MongoDB, 2.8× smaller | – |
| Disk after compaction: data + indexes | 33.02 MB | 187.94 MB | MongoDB, 5.7× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000 documents | 12.2 ms | 934 ms (write + view refresh) | MongoDB, 77× faster | clear (3 vs 3 measurements, ranges apart) |
| Update 1,000 documents | 11.4 ms | 839 ms (write + view refresh) | MongoDB, 73× faster | clear (3 vs 3 measurements, ranges apart) |
| Delete 1,000 documents | 12.5 ms | 906 ms (write + view refresh) | MongoDB, 73× faster | clear (3 vs 3 measurements, ranges apart) |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on both workloads (6.0× to 9.4×).
* Insert 100,000 records (every load of the run): MongoDB 1,370 ops/s, CouchDB 230 ops/s (MongoDB, 6.0× higher).
* DBLP queries with indexes: MongoDB is faster on all 7 queries (1.1× to 51×).
* Build every secondary index (one after the other): MongoDB 0.4 s, CouchDB 51.1 s (MongoDB, 136× faster).
* Disk after compaction: the data: MongoDB 26.51 MB, CouchDB 73.18 MB (MongoDB, 2.8× smaller).
* Disk after compaction: data + indexes: MongoDB 33.02 MB, CouchDB 187.94 MB (MongoDB, 5.7× smaller).
* DBLP writes with the indexes: MongoDB is faster on all 3 operations (73× to 77×).

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 2,412 [2,404 – 2,428] | 256 [256 – 259] |
| Workload C | 4,667 [4,630 – 4,706] | 780 [779 – 789] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 1,373 [1,364 – 1,374] | 229 [229 – 230] |
| Workload C | 1,366 [1,351 – 1,375] | 231 [230 – 232] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 |
|---|---|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 215 | 249 | 342 | 1,361 | 1,736 | 2,013 |
| Workload A | UPDATE | 605 | 913 | 1,049 | 6,426 | 7,243 | 8,327 |
| Workload C | READ | 209 | 239 | 336 | 1,275 | 1,459 | 1,575 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 300 | 316 µs | 458 µs | 297 µs | 1.3 ms |
| point_read | CouchDB | primary | 300 | 1.5 ms | 1.7 ms | 1.3 ms | 1.9 ms |
| author_search | MongoDB | index | 60 | 352 µs | 418 µs | 330 µs | 434 µs |
| author_search | CouchDB | view | 60 | 2.5 ms | 3.2 ms | 2.1 ms | 3.7 ms |
| year_type_filter | MongoDB | index | 60 | 1.4 ms | 10.7 ms | 833 µs | 15.1 ms |
| year_type_filter | CouchDB | mango | 60 | 73.7 ms | 860 ms | 27.3 ms | 1.2 s |
| year_type_filter | CouchDB | view | 60 | 71.3 ms | 837 ms | 23.8 ms | 1.2 s |
| per_year | MongoDB | index | 3 | 34.5 ms | 35.5 ms | 33.4 ms | 35.6 ms |
| per_year | CouchDB | view | 3 | 37.8 ms | 37.8 ms | 36.3 ms | 37.8 ms |
| top_venues | MongoDB | index | 3 | 64.4 ms | 66.6 ms | 62.8 ms | 66.9 ms |
| top_venues | CouchDB | view | 3 | 408 ms | 416 ms | 399 ms | 417 ms |
| top_authors | MongoDB | index | 3 | 270 ms | 272 ms | 264 ms | 273 ms |
| top_authors | CouchDB | view | 3 | 5.1 s | 5.1 s | 5.1 s | 5.1 s |
| coauthors | MongoDB | index | 60 | 468 µs | 570 µs | 417 µs | 853 µs |
| coauthors | CouchDB | view | 60 | 2.5 ms | 3.4 ms | 2.0 ms | 3.8 ms |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 14.2 s | 64.67 MB | 64.68 MB |
| type_year | CouchDB | mango | 6.8 s | 21.93 MB | 21.93 MB |
| type_year | CouchDB | view | 10.2 s | 9.70 MB | 9.70 MB |
| venue | CouchDB | view | 9.9 s | 9.02 MB | 9.02 MB |
| year | CouchDB | view | 9.9 s | 9.37 MB | 9.37 MB |
| author | MongoDB | author_1 | 0.2 s | 5.24 MB | 5.24 MB |
| type_year | MongoDB | type_1_year_1 | 0.1 s | 708.61 kB | 708.61 kB |
| year | MongoDB | year_1 | 0.1 s | 565.25 kB | 565.25 kB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 26.51 MB | _id 2.24 MB, data 24.26 MB |
| MongoDB | data + indexes | 33.02 MB | _id 2.24 MB, author (author_1) 5.24 MB, data 24.26 MB, type_year (type_1_year_1) 708.61 kB, year (year_1) 565.25 kB |
| CouchDB | data only | 73.18 MB | data 73.18 MB |
| CouchDB | data + indexes | 187.94 MB | author (view) 64.68 MB, data 73.24 MB, type_year (mango) 21.93 MB, type_year (view) 9.70 MB, venue (view) 9.02 MB, year (view) 9.37 MB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 12.2 ms | 11.4 ms | 12.5 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 83.0 ms + 851 ms refresh | 231 ms + 615 ms refresh | 218 ms + 688 ms refresh |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-12-01T02:18:52+01:00 | 2026-12-01T03:42:43+01:00 |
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
| git_commit | 6be6603 | 6be6603 |
| git_dirty | yes | yes |
| python_version | 3.12.10 | 3.12.10 |
| kernel | Windows 11 | Windows 11 |
| cpu | AMD Ryzen 5 9600X 6-Core Processor | AMD Ryzen 5 9600X 6-Core Processor |
| cpu_count | 12 | 12 |
| cpus_available | 12 | 12 |
| memory_limit | unknown | unknown |
| power_ac | yes | yes |
| power_profile | unknown | unknown |
| cpu_governor | unknown | unknown |
| cpu_epp | unknown | unknown |
| measurement_conditions | ok | ok |
| mongodb_image | mongo:7.0.43@sha256:9854f7139445d766a9523571d6f047530c45547460ffcf8259eb2bf4264632ca | mongo:7.0.43@sha256:9854f7139445d766a9523571d6f047530c45547460ffcf8259eb2bf4264632ca |
| mongodb_cpuset | 6-8 | 6-8 |
| mongodb_memory_bytes | 4294967296 | 4294967296 |
| couchdb_image | couchdb:3.5.2@sha256:8cf5f8442585c346d2717ff0ad95605731d2f19f67b8367840baa8d3b24ebc31 | couchdb:3.5.2@sha256:8cf5f8442585c346d2717ff0ad95605731d2f19f67b8367840baa8d3b24ebc31 |
| couchdb_cpuset | 6-8 | 6-8 |
| couchdb_memory_bytes | 4294967296 | 4294967296 |
| client_image | sha256:42fcaa64ddf3d34764236f10ce48e8434efc14f9aedd9207fc1674e844e018fb | sha256:42fcaa64ddf3d34764236f10ce48e8434efc14f9aedd9207fc1674e844e018fb |
| client_cpuset | 9-11 | 9-11 |
| client_memory | 2048m | 2048m |
| java_version | openjdk version "21.0.12.1" 2026-08-18 LTS | openjdk version "21.0.12.1" 2026-08-18 LTS |
| jsonl |  | dblp-random-100000.jsonl |
| jsonl_sha256 |  | e1a5b0b38d97ee82821220e48f4e804f31d8701ab8db3a07fa54e6e19af3b288 |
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
* `2026-12-01_02-18-52.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-12-01_02-18-52_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
