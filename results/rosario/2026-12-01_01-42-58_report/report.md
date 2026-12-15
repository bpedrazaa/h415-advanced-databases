# MongoDB vs CouchDB: run 2026-12-01_01-42-58

custom mode · started 2026-12-01 01:42 · YCSB + DBLP · YCSB 10,000 records, 100,000 operations, 3 repetitions · DBLP 10,000 documents, 3 repetitions

## ! Usable for the report: yes, with reservations

* the code had uncommitted changes (git_dirty=yes): the exact code measured cannot be found again
* DBLP: a random sample of 10,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 2,402 ops/s | 284 ops/s | MongoDB, 8.5× higher | clear (3 vs 3 measurements, ranges apart) |
| Workload C: 100% reads | 4,669 ops/s | 885 ops/s | MongoDB, 5.3× higher | clear (3 vs 3 measurements, ranges apart) |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 10,000 records (every load of the run) | 1,204 ops/s | 254 ops/s | MongoDB, 4.7× higher | clear (6 vs 6 measurements, ranges apart) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| point_read: the document with a given key | 320 µs (primary) | 1.4 ms (primary) | MongoDB, 4.4× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 356 µs (index) | 2.1 ms (view) | MongoDB, 6.0× faster | clear (20/20 parameters) |
| year_type_filter: the publications of a type between two years | 1.0 ms (index) | 30.3 ms (view) | MongoDB, 30× faster | clear (20/20 parameters) |
| per_year: number of publications per year | 3.9 ms (index) | 15.7 ms (view) | MongoDB, 4.0× faster | clear (3 vs 3 measurements, ranges apart) |
| top_venues: the 20 venues with most publications | 8.0 ms (index) | 85.5 ms (view) | MongoDB, 11× faster | clear (3 vs 3 measurements, ranges apart) |
| top_authors: the 20 authors with most publications | 24.4 ms (index) | 625 ms (view) | MongoDB, 26× faster | clear (3 vs 3 measurements, ranges apart) |
| coauthors: the co-authors of an author | 461 µs (index) | 2.3 ms (view) | MongoDB, 4.9× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---:|
| Build every secondary index (one after the other) | 0.1 s (3 indexes) | 5.0 s (5 indexes) | MongoDB, 85× faster | – |
| Disk after compaction: the data | 2.72 MB | 7.00 MB | MongoDB, 2.6× smaller | – |
| Disk after compaction: data + indexes | 3.55 MB | 17.88 MB | MongoDB, 5.0× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000 documents | 11.2 ms | 1.0 s (write + view refresh) | MongoDB, 94× faster | clear (3 vs 3 measurements, ranges apart) |
| Update 1,000 documents | 11.3 ms | 1.0 s (write + view refresh) | MongoDB, 91× faster | clear (3 vs 3 measurements, ranges apart) |
| Delete 1,000 documents | 11.1 ms | 792 ms (write + view refresh) | MongoDB, 71× faster | clear (3 vs 3 measurements, ranges apart) |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on both workloads (5.3× to 8.5×).
* Insert 10,000 records (every load of the run): MongoDB 1,204 ops/s, CouchDB 254 ops/s (MongoDB, 4.7× higher).
* DBLP queries with indexes: MongoDB is faster on all 7 queries (4.0× to 30×).
* Build every secondary index (one after the other): MongoDB 0.1 s, CouchDB 5.0 s (MongoDB, 85× faster).
* Disk after compaction: the data: MongoDB 2.72 MB, CouchDB 7.00 MB (MongoDB, 2.6× smaller).
* Disk after compaction: data + indexes: MongoDB 3.55 MB, CouchDB 17.88 MB (MongoDB, 5.0× smaller).
* DBLP writes with the indexes: MongoDB is faster on all 3 operations (71× to 94×).

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 2,402 [2,386 – 2,406] | 284 [282 – 284] |
| Workload C | 4,669 [4,662 – 4,696] | 885 [881 – 910] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 1,201 [1,198 – 1,202] | 257 [249 – 257] |
| Workload C | 1,220 [1,206 – 1,228] | 253 [250 – 255] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 |
|---|---|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 214 | 249 | 344 | 1,237 | 1,574 | 1,811 |
| Workload A | UPDATE | 609 | 909 | 1,032 | 5,796 | 6,651 | 7,775 |
| Workload C | READ | 209 | 238 | 331 | 1,123 | 1,301 | 1,405 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 300 | 320 µs | 442 µs | 297 µs | 1.2 ms |
| point_read | CouchDB | primary | 300 | 1.4 ms | 1.6 ms | 1.2 ms | 1.9 ms |
| author_search | MongoDB | index | 60 | 356 µs | 427 µs | 341 µs | 444 µs |
| author_search | CouchDB | view | 60 | 2.1 ms | 2.6 ms | 1.9 ms | 2.7 ms |
| year_type_filter | MongoDB | index | 60 | 1.0 ms | 2.0 ms | 556 µs | 2.2 ms |
| year_type_filter | CouchDB | mango | 60 | 31.2 ms | 110 ms | 18.1 ms | 119 ms |
| year_type_filter | CouchDB | view | 60 | 30.3 ms | 108 ms | 16.9 ms | 112 ms |
| per_year | MongoDB | index | 3 | 3.9 ms | 6.0 ms | 3.8 ms | 6.2 ms |
| per_year | CouchDB | view | 3 | 15.7 ms | 22.0 ms | 15.0 ms | 22.6 ms |
| top_venues | MongoDB | index | 3 | 8.0 ms | 8.8 ms | 7.8 ms | 8.8 ms |
| top_venues | CouchDB | view | 3 | 85.5 ms | 87.8 ms | 84.9 ms | 88.1 ms |
| top_authors | MongoDB | index | 3 | 24.4 ms | 26.9 ms | 21.1 ms | 27.2 ms |
| top_authors | CouchDB | view | 3 | 625 ms | 626 ms | 624 ms | 626 ms |
| coauthors | MongoDB | index | 60 | 461 µs | 556 µs | 437 µs | 662 µs |
| coauthors | CouchDB | view | 60 | 2.3 ms | 2.6 ms | 1.9 ms | 2.7 ms |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 1.3 s | 5.25 MB | 5.25 MB |
| type_year | CouchDB | mango | 0.7 s | 2.25 MB | 2.25 MB |
| type_year | CouchDB | view | 1.0 s | 1.06 MB | 1.06 MB |
| venue | CouchDB | view | 1.0 s | 1.24 MB | 1.24 MB |
| year | CouchDB | view | 1.0 s | 1.01 MB | 1.01 MB |
| author | MongoDB | author_1 | 0.0 s | 663.55 kB | 663.55 kB |
| type_year | MongoDB | type_1_year_1 | 0.0 s | 94.21 kB | 94.21 kB |
| year | MongoDB | year_1 | 0.0 s | 73.73 kB | 73.73 kB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 2.72 MB | _id 258.05 kB, data 2.46 MB |
| MongoDB | data + indexes | 3.55 MB | _id 258.05 kB, author (author_1) 663.55 kB, data 2.46 MB, type_year (type_1_year_1) 94.21 kB, year (year_1) 73.73 kB |
| CouchDB | data only | 7.00 MB | data 7.00 MB |
| CouchDB | data + indexes | 17.88 MB | author (view) 5.25 MB, data 7.07 MB, type_year (mango) 2.25 MB, type_year (view) 1.06 MB, venue (view) 1.24 MB, year (view) 1.01 MB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 11.2 ms | 11.3 ms | 11.1 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 75.3 ms + 973 ms refresh | 210 ms + 815 ms refresh | 193 ms + 597 ms refresh |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-12-01T01:42:58+01:00 | 2026-12-01T02:17:46+01:00 |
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
| jsonl |  | dblp-random-10000.jsonl |
| jsonl_sha256 |  | 3b80aef190488e5c2a58f6cad0c106434298316efe9aefced6444484cb8b4796 |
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
* `2026-12-01_01-42-58.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-12-01_01-42-58_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
