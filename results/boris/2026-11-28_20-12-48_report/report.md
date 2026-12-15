# MongoDB vs CouchDB: run 2026-11-28_20-12-48

custom mode · started 2026-11-28 20:12 · YCSB + DBLP · YCSB 1,000 records, 100,000 operations, 3 repetitions · DBLP 1,000 documents, 3 repetitions

## ! Usable for the report: yes, with reservations

* DBLP: a random sample of 1,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 2,723 ops/s | 308 ops/s | MongoDB, 8.8× higher | clear (3 vs 3 measurements, ranges apart) |
| Workload C: 100% reads | 5,950 ops/s | 1,033 ops/s | MongoDB, 5.8× higher | clear (3 vs 3 measurements, ranges apart) |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000 records (every load of the run) | 564 ops/s | 231 ops/s | MongoDB, 2.4× higher | clear (6 vs 6 measurements, ranges apart) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| point_read: the document with a given key | 327 µs (primary) | 1.8 ms (primary) | MongoDB, 5.6× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 339 µs (index) | 2.4 ms (view) | MongoDB, 7.0× faster | clear (20/20 parameters) |
| year_type_filter: the publications of a type between two years | 1.3 ms (index) | 15.5 ms (view) | MongoDB, 12× faster | clear (5/5 parameters) |
| per_year: number of publications per year | 1.3 ms (index) | 5.3 ms (view) | MongoDB, 4.1× faster | clear (3 vs 3 measurements, ranges apart) |
| top_venues: the 20 venues with most publications | 2.5 ms (index) | 15.6 ms (view) | MongoDB, 6.3× faster | clear (3 vs 3 measurements, ranges apart) |
| top_authors: the 20 authors with most publications | 5.1 ms (index) | 78.2 ms (view) | MongoDB, 15× faster | clear (3 vs 3 measurements, ranges apart) |
| coauthors: the co-authors of an author | 564 µs (index) | 2.2 ms (view) | MongoDB, 3.9× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---:|
| Build every secondary index (one after the other) | 0.1 s (3 indexes) | 0.8 s (5 indexes) | MongoDB, 11× faster | – |
| Disk after compaction: the data | 319.49 kB | 623.01 kB | MongoDB, 2.0× smaller | – |
| Disk after compaction: data + indexes | 454.66 kB | 1.58 MB | MongoDB, 3.5× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | Better | Consistency |
|---|---:|---:|---|---|
| Insert 1,000 documents | 21.8 ms | 702 ms (write + view refresh) | MongoDB, 32× faster | clear (3 vs 3 measurements, ranges apart) |
| Update 1,000 documents | 54.9 ms | 862 ms (write + view refresh) | MongoDB, 16× faster | clear (3 vs 3 measurements, ranges apart) |
| Delete 1,000 documents | 23.2 ms | 453 ms (write + view refresh) | MongoDB, 20× faster | clear (3 vs 3 measurements, ranges apart) |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on both workloads (5.8× to 8.8×).
* Insert 1,000 records (every load of the run): MongoDB 564 ops/s, CouchDB 231 ops/s (MongoDB, 2.4× higher).
* DBLP queries with indexes: MongoDB is faster on all 7 queries (3.9× to 15×).
* Build every secondary index (one after the other): MongoDB 0.1 s, CouchDB 0.8 s (MongoDB, 11× faster).
* Disk after compaction: the data: MongoDB 319.49 kB, CouchDB 623.01 kB (MongoDB, 2.0× smaller).
* Disk after compaction: data + indexes: MongoDB 454.66 kB, CouchDB 1.58 MB (MongoDB, 3.5× smaller).
* DBLP writes with the indexes: MongoDB is faster on all 3 operations (16× to 32×).

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 2,723 [2,080 – 2,752] | 308 [280 – 313] |
| Workload C | 5,950 [4,831 – 6,092] | 1,033 [893 – 1,040] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB |
|---|---:|---:|
| Workload A | 591 [457 – 592] | 220 [213 – 246] |
| Workload C | 561 [463 – 567] | 242 [218 – 247] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 |
|---|---|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 205 | 299 | 591 | 1,306 | 1,782 | 2,763 |
| Workload A | UPDATE | 516 | 841 | 1,197 | 5,170 | 7,511 | 9,543 |
| Workload C | READ | 163 | 278 | 538 | 960 | 1,096 | 1,339 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 300 | 327 µs | 424 µs | 268 µs | 1.6 ms |
| point_read | CouchDB | primary | 300 | 1.8 ms | 2.1 ms | 1.5 ms | 2.3 ms |
| author_search | MongoDB | index | 60 | 339 µs | 390 µs | 300 µs | 474 µs |
| author_search | CouchDB | view | 60 | 2.4 ms | 3.2 ms | 2.1 ms | 8.1 ms |
| year_type_filter | MongoDB | index | 15 | 1.3 ms | 1.4 ms | 860 µs | 1.6 ms |
| year_type_filter | CouchDB | mango | 15 | 19.2 ms | 36.5 ms | 14.5 ms | 46.6 ms |
| year_type_filter | CouchDB | view | 15 | 15.5 ms | 18.5 ms | 13.7 ms | 19.3 ms |
| per_year | MongoDB | index | 3 | 1.3 ms | 1.7 ms | 1.3 ms | 1.8 ms |
| per_year | CouchDB | view | 3 | 5.3 ms | 8.0 ms | 5.1 ms | 8.3 ms |
| top_venues | MongoDB | index | 3 | 2.5 ms | 2.6 ms | 2.4 ms | 2.6 ms |
| top_venues | CouchDB | view | 3 | 15.6 ms | 17.9 ms | 15.2 ms | 18.1 ms |
| top_authors | MongoDB | index | 3 | 5.1 ms | 5.2 ms | 5.0 ms | 5.2 ms |
| top_authors | CouchDB | view | 3 | 78.2 ms | 79.8 ms | 68.0 ms | 80.0 ms |
| coauthors | MongoDB | index | 60 | 564 µs | 615 µs | 502 µs | 779 µs |
| coauthors | CouchDB | view | 60 | 2.2 ms | 2.5 ms | 2.0 ms | 2.9 ms |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 0.3 s | 474.90 kB | 474.90 kB |
| type_year | CouchDB | mango | 0.2 s | 98.76 kB | 98.76 kB |
| type_year | CouchDB | view | 0.1 s | 97.98 kB | 97.98 kB |
| venue | CouchDB | view | 0.1 s | 116.77 kB | 116.77 kB |
| year | CouchDB | view | 0.1 s | 109.47 kB | 109.47 kB |
| author | MongoDB | author_1 | 0.0 s | 86.02 kB | 86.02 kB |
| type_year | MongoDB | type_1_year_1 | 0.0 s | 24.58 kB | 24.58 kB |
| year | MongoDB | year_1 | 0.0 s | 24.58 kB | 24.58 kB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 319.49 kB | _id 40.96 kB, data 278.53 kB |
| MongoDB | data + indexes | 454.66 kB | _id 40.96 kB, author (author_1) 86.02 kB, data 278.53 kB, type_year (type_1_year_1) 24.58 kB, year (year_1) 24.58 kB |
| CouchDB | data only | 623.01 kB | data 623.01 kB |
| CouchDB | data + indexes | 1.58 MB | author (view) 474.90 kB, data 684.46 kB, type_year (mango) 98.76 kB, type_year (view) 97.98 kB, venue (view) 116.77 kB, year (view) 109.47 kB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 21.8 ms | 54.9 ms | 23.2 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 90.3 ms + 614 ms refresh | 281 ms + 582 ms refresh | 223 ms + 232 ms refresh |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-11-28T20:12:48+01:00 | 2026-11-28T20:39:20+01:00 |
| part | ycsb | dblp |
| mode | custom | custom |
| config | bench/presets/sizes/1k.toml | bench/presets/sizes/1k.toml |
| databases | mongodb couchdb | mongodb couchdb |
| workloads | workloada workloadc |  |
| records | 1000 |  |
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
| jsonl |  | dblp-random-1000.jsonl |
| jsonl_sha256 |  | b0cdd2a79155ecad16cdd9d56d847b63551b906682de5c4de76870f2b5ec477f |
| documents |  | 1000 |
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
* `2026-11-28_20-12-48.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-11-28_20-12-48_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
