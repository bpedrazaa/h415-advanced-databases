# MongoDB vs CouchDB: run 2026-11-28_20-40-01

custom mode · started 2026-11-28 20:40 · YCSB + DBLP · YCSB 10,000 records, 100,000 operations, 3 repetitions · DBLP 10,000 documents, 3 repetitions

## ! Usable for the report: yes, with reservations

* DBLP: a random sample of 10,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 2,336 ops/s | 297 ops/s | MongoDB, 7.9× higher | clear (3 vs 3 measurements, ranges apart) |
| Workload C: 100% reads | 5,297 ops/s | 917 ops/s | MongoDB, 5.8× higher | clear (3 vs 3 measurements, ranges apart) |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 10,000 records (every load of the run) | 1,152 ops/s | 262 ops/s | MongoDB, 4.4× higher | clear (6 vs 6 measurements, ranges apart) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| point_read: the document with a given key | 344 µs (primary) | 1.9 ms (primary) | MongoDB, 5.6× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 416 µs (index) | 2.4 ms (view) | MongoDB, 5.8× faster | clear (20/20 parameters) |
| year_type_filter: the publications of a type between two years | 2.0 ms (index) | 30.3 ms (mango) | MongoDB, 16× faster | clear (20/20 parameters) |
| per_year: number of publications per year | 10.3 ms (index) | 12.3 ms (view) | MongoDB, 1.2× faster | uncertain (3 vs 3 measurements, ranges overlap) |
| top_venues: the 20 venues with most publications | 21.8 ms (index) | 108 ms (view) | MongoDB, 4.9× faster | clear (3 vs 3 measurements, ranges apart) |
| top_authors: the 20 authors with most publications | 61.2 ms (index) | 728 ms (view) | MongoDB, 12× faster | clear (3 vs 3 measurements, ranges apart) |
| coauthors: the co-authors of an author | 688 µs (index) | 2.7 ms (view) | MongoDB, 3.9× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---:|
| Build every secondary index (one after the other) | 0.1 s (3 indexes) | 5.9 s (5 indexes) | MongoDB, 42× faster | – |
| Disk after compaction: the data | 2.70 MB | 7.00 MB | MongoDB, 2.6× smaller | – |
| Disk after compaction: data + indexes | 3.52 MB | 22.58 MB | MongoDB, 6.4× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000 documents | 32.7 ms | 873 ms (write + view refresh) | MongoDB, 27× faster | clear (3 vs 3 measurements, ranges apart) |
| Update 1,000 documents | 57.9 ms | 971 ms (write + view refresh) | MongoDB, 17× faster | clear (3 vs 3 measurements, ranges apart) |
| Delete 1,000 documents | 26.4 ms | 613 ms (write + view refresh) | MongoDB, 23× faster | clear (3 vs 3 measurements, ranges apart) |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on both workloads (5.8× to 7.9×).
* Insert 10,000 records (every load of the run): MongoDB 1,152 ops/s, CouchDB 262 ops/s (MongoDB, 4.4× higher).
* DBLP queries with indexes: MongoDB is faster on all 7 queries (1.2× to 16×).
* Build every secondary index (one after the other): MongoDB 0.1 s, CouchDB 5.9 s (MongoDB, 42× faster).
* Disk after compaction: the data: MongoDB 2.70 MB, CouchDB 7.00 MB (MongoDB, 2.6× smaller).
* Disk after compaction: data + indexes: MongoDB 3.52 MB, CouchDB 22.58 MB (MongoDB, 6.4× smaller).
* DBLP writes with the indexes: MongoDB is faster on all 3 operations (17× to 27×).
* 1 of 16 comparisons are uncertain or rest on a single measurement (column Consistency): do not conclude from them alone.

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 2,336 [2,312 – 2,754] | 297 [291 – 298] |
| Workload C | 5,297 [5,288 – 5,977] | 917 [914 – 937] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 1,170 [1,135 – 1,318] | 264 [259 – 273] |
| Workload C | 1,118 [1,096 – 1,293] | 260 [243 – 264] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 |
|---|---|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 238 | 362 | 712 | 1,375 | 1,973 | 3,029 |
| Workload A | UPDATE | 603 | 986 | 1,715 | 5,345 | 7,767 | 10,039 |
| Workload C | READ | 183 | 306 | 638 | 1,081 | 1,463 | 2,273 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 300 | 344 µs | 510 µs | 267 µs | 975 µs |
| point_read | CouchDB | primary | 300 | 1.9 ms | 2.5 ms | 1.6 ms | 4.7 ms |
| author_search | MongoDB | index | 60 | 416 µs | 564 µs | 347 µs | 633 µs |
| author_search | CouchDB | view | 60 | 2.4 ms | 3.3 ms | 2.2 ms | 4.2 ms |
| year_type_filter | MongoDB | index | 60 | 2.0 ms | 5.3 ms | 1.3 ms | 12.5 ms |
| year_type_filter | CouchDB | mango | 60 | 30.3 ms | 101 ms | 15.7 ms | 136 ms |
| year_type_filter | CouchDB | view | 60 | 32.7 ms | 94.9 ms | 14.4 ms | 136 ms |
| per_year | MongoDB | index | 3 | 10.3 ms | 13.7 ms | 9.7 ms | 14.1 ms |
| per_year | CouchDB | view | 3 | 12.3 ms | 12.6 ms | 8.7 ms | 12.6 ms |
| top_venues | MongoDB | index | 3 | 21.8 ms | 24.6 ms | 19.2 ms | 24.9 ms |
| top_venues | CouchDB | view | 3 | 108 ms | 108 ms | 105 ms | 108 ms |
| top_authors | MongoDB | index | 3 | 61.2 ms | 64.9 ms | 60.8 ms | 65.3 ms |
| top_authors | CouchDB | view | 3 | 728 ms | 754 ms | 712 ms | 757 ms |
| coauthors | MongoDB | index | 60 | 688 µs | 2.9 ms | 549 µs | 13.2 ms |
| coauthors | CouchDB | view | 60 | 2.7 ms | 3.9 ms | 2.2 ms | 11.3 ms |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 1.7 s | 7.34 MB | 7.34 MB |
| type_year | CouchDB | mango | 0.8 s | 2.21 MB | 2.21 MB |
| type_year | CouchDB | view | 1.2 s | 1.96 MB | 1.96 MB |
| venue | CouchDB | view | 1.1 s | 2.21 MB | 2.21 MB |
| year | CouchDB | view | 1.0 s | 1.80 MB | 1.80 MB |
| author | MongoDB | author_1 | 0.1 s | 655.36 kB | 655.36 kB |
| type_year | MongoDB | type_1_year_1 | 0.0 s | 94.21 kB | 94.21 kB |
| year | MongoDB | year_1 | 0.0 s | 73.73 kB | 73.73 kB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 2.70 MB | _id 258.05 kB, data 2.44 MB |
| MongoDB | data + indexes | 3.52 MB | _id 258.05 kB, author (author_1) 655.36 kB, data 2.44 MB, type_year (type_1_year_1) 94.21 kB, year (year_1) 73.73 kB |
| CouchDB | data only | 7.00 MB | data 7.00 MB |
| CouchDB | data + indexes | 22.58 MB | author (view) 7.34 MB, data 7.06 MB, type_year (mango) 2.21 MB, type_year (view) 1.96 MB, venue (view) 2.21 MB, year (view) 1.80 MB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 32.7 ms | 57.9 ms | 26.4 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 92.0 ms + 781 ms refresh | 294 ms + 684 ms refresh | 231 ms + 382 ms refresh |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-11-28T20:40:01+01:00 | 2026-11-28T21:11:14+01:00 |
| part | ycsb | dblp |
| mode | custom | custom |
| config | bench/presets/sizes/10k.toml | bench/presets/sizes/10k.toml |
| databases | mongodb couchdb | mongodb couchdb |
| workloads | workloada workloadc |  |
| records | 10000 |  |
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
| jsonl |  | dblp-random-10000.jsonl |
| jsonl_sha256 |  | 28f4d0549db637531bd32f9a36b0952ef805ebe4aaea72350464b3aafe20570a |
| documents |  | 10000 |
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
* `2026-11-28_20-40-01.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-11-28_20-40-01_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
