# MongoDB vs CouchDB: run 2026-12-01_03-45-37

custom mode · started 2026-12-01 03:45 · YCSB + DBLP · YCSB 1,000,000 records, 100,000 operations, 3 repetitions · DBLP 1,000,000 documents, 3 repetitions

## ! Usable for the report: yes, with reservations

* the code had uncommitted changes (git_dirty=yes): the exact code measured cannot be found again
* DBLP: a random sample of 1,000,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 2,353 ops/s | 220 ops/s | MongoDB, 11× higher | clear (3 vs 3 measurements, ranges apart) |
| Workload C: 100% reads | 4,614 ops/s | 645 ops/s | MongoDB, 7.2× higher | clear (3 vs 3 measurements, ranges apart) |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000,000 records (every load of the run) | 1,381 ops/s | 207 ops/s | MongoDB, 6.7× higher | clear (6 vs 6 measurements, ranges apart) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| point_read: the document with a given key | 337 µs (primary) | 1.7 ms (primary) | MongoDB, 5.0× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 405 µs (index) | 3.4 ms (view) | MongoDB, 8.4× faster | clear (20/20 parameters) |
| year_type_filter: the publications of a type between two years | 1.6 ms (index) | 95.6 ms (view) | MongoDB, 61× faster | clear (20/20 parameters) |
| per_year: number of publications per year | 324 ms (index) | 78.5 ms (view) | CouchDB, 4.1× faster | clear (3 vs 3 measurements, ranges apart) |
| top_venues: the 20 venues with most publications | 581 ms (index) | 1.9 s (view) | MongoDB, 3.2× faster | clear (3 vs 3 measurements, ranges apart) |
| top_authors: the 20 authors with most publications | 4.4 s (index) | 32.5 s (view) | MongoDB, 7.3× faster | clear (3 vs 3 measurements, ranges apart) |
| coauthors: the co-authors of an author | 557 µs (index) | 3.3 ms (view) | MongoDB, 5.9× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---:|
| Build every secondary index (one after the other) | 4.5 s (3 indexes) | 8 min 32 s (5 indexes) | MongoDB, 115× faster | – |
| Disk after compaction: the data | 253.37 MB | 740.19 MB | MongoDB, 2.9× smaller | – |
| Disk after compaction: data + indexes | 307.40 MB | 1.96 GB | MongoDB, 6.4× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000 documents | 13.6 ms | 1.3 s (write + view refresh) | MongoDB, 97× faster | clear (3 vs 3 measurements, ranges apart) |
| Update 1,000 documents | 11.2 ms | 1.1 s (write + view refresh) | MongoDB, 97× faster | clear (3 vs 3 measurements, ranges apart) |
| Delete 1,000 documents | 13.4 ms | 1.3 s (write + view refresh) | MongoDB, 99× faster | clear (3 vs 3 measurements, ranges apart) |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on both workloads (7.2× to 11×).
* Insert 1,000,000 records (every load of the run): MongoDB 1,381 ops/s, CouchDB 207 ops/s (MongoDB, 6.7× higher).
* DBLP queries with indexes: MongoDB is faster on 6 of 7 queries (3.2× to 61×); CouchDB is faster on per_year (4.1×).
* Build every secondary index (one after the other): MongoDB 4.5 s, CouchDB 8 min 32 s (MongoDB, 115× faster).
* Disk after compaction: the data: MongoDB 253.37 MB, CouchDB 740.19 MB (MongoDB, 2.9× smaller).
* Disk after compaction: data + indexes: MongoDB 307.40 MB, CouchDB 1.96 GB (MongoDB, 6.4× smaller).
* DBLP writes with the indexes: MongoDB is faster on all 3 operations (97× to 99×).

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 2,353 [2,349 – 2,381] | 220 [219 – 220] |
| Workload C | 4,614 [4,548 – 4,626] | 645 [643 – 646] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 1,375 [1,371 – 1,380] | 207 [206 – 207] |
| Workload C | 1,382 [1,381 – 1,386] | 208 [207 – 208] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 |
|---|---|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 221 | 260 | 354 | 1,617 | 2,061 | 2,477 |
| Workload A | UPDATE | 617 | 937 | 1,079 | 7,497 | 8,415 | 9,079 |
| Workload C | READ | 212 | 242 | 336 | 1,543 | 1,789 | 1,930 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 300 | 337 µs | 381 µs | 317 µs | 432 µs |
| point_read | CouchDB | primary | 300 | 1.7 ms | 1.9 ms | 1.5 ms | 2.1 ms |
| author_search | MongoDB | index | 60 | 405 µs | 512 µs | 355 µs | 698 µs |
| author_search | CouchDB | view | 60 | 3.4 ms | 12.2 ms | 2.5 ms | 13.7 ms |
| year_type_filter | MongoDB | index | 60 | 1.6 ms | 14.9 ms | 633 µs | 27.0 ms |
| year_type_filter | CouchDB | mango | 60 | 100 ms | 1.4 s | 30.9 ms | 2.7 s |
| year_type_filter | CouchDB | view | 60 | 95.6 ms | 1.4 s | 31.6 ms | 2.6 s |
| per_year | MongoDB | index | 3 | 324 ms | 344 ms | 322 ms | 346 ms |
| per_year | CouchDB | view | 3 | 78.5 ms | 78.6 ms | 78.2 ms | 78.6 ms |
| top_venues | MongoDB | index | 3 | 581 ms | 583 ms | 579 ms | 583 ms |
| top_venues | CouchDB | view | 3 | 1.9 s | 1.9 s | 1.9 s | 1.9 s |
| top_authors | MongoDB | index | 3 | 4.4 s | 4.4 s | 4.4 s | 4.4 s |
| top_authors | CouchDB | view | 3 | 32.5 s | 32.5 s | 32.3 s | 32.5 s |
| coauthors | MongoDB | index | 60 | 557 µs | 861 µs | 443 µs | 956 µs |
| coauthors | CouchDB | view | 60 | 3.3 ms | 13.9 ms | 2.4 ms | 14.7 ms |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 152.3 s | 679.17 MB | 679.19 MB |
| type_year | CouchDB | mango | 68.4 s | 231.35 MB | 231.36 MB |
| type_year | CouchDB | view | 101.0 s | 119.09 MB | 119.10 MB |
| venue | CouchDB | view | 93.2 s | 78.57 MB | 78.57 MB |
| year | CouchDB | view | 97.4 s | 114.95 MB | 114.95 MB |
| author | MongoDB | author_1 | 2.9 s | 42.50 MB | 42.50 MB |
| type_year | MongoDB | type_1_year_1 | 0.8 s | 5.95 MB | 5.95 MB |
| year | MongoDB | year_1 | 0.7 s | 5.59 MB | 5.59 MB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 253.37 MB | _id 21.86 MB, data 231.50 MB |
| MongoDB | data + indexes | 307.40 MB | _id 21.86 MB, author (author_1) 42.50 MB, data 231.50 MB, type_year (type_1_year_1) 5.95 MB, year (year_1) 5.59 MB |
| CouchDB | data only | 740.19 MB | data 740.19 MB |
| CouchDB | data + indexes | 1.96 GB | author (view) 679.19 MB, data 740.25 MB, type_year (mango) 231.36 MB, type_year (view) 119.10 MB, venue (view) 78.57 MB, year (view) 114.95 MB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 13.6 ms | 11.2 ms | 13.4 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 82.1 ms + 1.2 s refresh | 254 ms + 829 ms refresh | 238 ms + 1.1 s refresh |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-12-01T03:45:37+01:00 | 2026-12-01T13:43:19+01:00 |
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
| jsonl |  | dblp-random-1000000.jsonl |
| jsonl_sha256 |  | f72b7fe0e15e780502f4eda76f86919d5f6c972adb93584c8383cea6726f3ca1 |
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
* `2026-12-01_03-45-37.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-12-01_03-45-37_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
