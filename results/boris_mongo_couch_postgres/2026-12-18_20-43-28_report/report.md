# MongoDB, CouchDB and PostgreSQL (baseline): run 2026-12-18_20-43-28

custom mode · started 2026-12-18 20:43 · YCSB + DBLP · YCSB 1,000,000 records, 100,000 operations, 1 repetition · DBLP 1,000,000 documents, 1 repetition

## ! Usable for the report: yes, with reservations

* YCSB: 1 repetition, too few to see how much the numbers vary (3 or more)
* DBLP: 1 repetition, too few to see how much the numbers vary (3 or more)
* DBLP: a random sample of 1,000,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 1,724 ops/s | 304 ops/s | 2,143 ops/s | PostgreSQL (baseline), 1.2× higher | single measurement |
| Workload B: 95% reads, 5% updates | 5,330 ops/s | 856 ops/s | 9,419 ops/s | PostgreSQL (baseline), 1.8× higher | single measurement |
| Workload C: 100% reads | 7,154 ops/s | 1,086 ops/s | 11,612 ops/s | PostgreSQL (baseline), 1.6× higher | single measurement |
| Workload D: 95% reads of the latest records, 5% inserts | 5,706 ops/s | 929 ops/s | 9,682 ops/s | PostgreSQL (baseline), 1.7× higher | single measurement |
| Workload E: 95% short scans, 5% inserts | 1,882 ops/s | 163 ops/s | 866 ops/s | MongoDB, 2.2× higher | single measurement |
| Workload F: 50% reads, 50% read-modify-writes | 1,390 ops/s | 246 ops/s | 3,489 ops/s | PostgreSQL (baseline), 2.5× higher | single measurement |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---:|
| Insert 1,000,000 records (every load of the run) | 1,600 ops/s | 240 ops/s | 1,543 ops/s | top two about equal (1.04×) | – |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| point_read: the document with a given key | 274 µs (primary) | 1.6 ms (primary) | 184 µs (primary) | PostgreSQL (baseline), 1.5× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 400 µs (index) | 2.9 ms (view) | 259 µs (index) | PostgreSQL (baseline), 1.5× faster | mostly (16/20 parameters) |
| year_type_filter: the publications of a type between two years | 2.2 ms (index) | 56.4 ms (mango) | 3.0 ms (index) | MongoDB, 1.4× faster | mostly (19/20 parameters) |
| per_year: number of publications per year | 734 ms (index) | 30.6 ms (view) | 70.6 ms (index) | CouchDB, 2.3× faster | single measurement |
| top_venues: the 20 venues with most publications | 1.2 s (index) | 1.1 s (view) | 70.6 ms (index) | PostgreSQL (baseline), 16× faster | single measurement |
| top_authors: the 20 authors with most publications | 8.2 s (index) | 35.7 s (view) | 4.7 s (index) | PostgreSQL (baseline), 1.7× faster | single measurement |
| coauthors: the co-authors of an author | 568 µs (index) | 2.9 ms (view) | 14.3 ms (index) | MongoDB, 5.1× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---:|
| Build every secondary index (one after the other) | 8.1 s (3 indexes) | 8 min 58 s (5 indexes) | 11.2 s (4 indexes) | MongoDB, 1.4× faster | – |
| Disk after compaction: the data | 249.68 MB | 738.52 MB | 679.39 MB | MongoDB, 2.7× smaller | – |
| Disk after compaction: data + indexes | 303.63 MB | 2.14 GB | 788.32 MB | MongoDB, 2.6× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Insert 1,000 documents | 96.8 ms | 1.1 s (write + view refresh) | 36.8 ms | PostgreSQL (baseline), 2.6× faster | single measurement |
| Update 1,000 documents | 43.7 ms | 865 ms (write + view refresh) | 31.0 ms | PostgreSQL (baseline), 1.4× faster | single measurement |
| Delete 1,000 documents | 25.3 ms | 776 ms (write + view refresh) | 4.6 ms | PostgreSQL (baseline), 5.5× faster | single measurement |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on workload E (2.2×); PostgreSQL (baseline) has the higher throughput on 5 of 6 workloads (1.2× to 2.5×).
* Insert 1,000,000 records (every load of the run): MongoDB 1,600 ops/s, CouchDB 240 ops/s, PostgreSQL (baseline) 1,543 ops/s (top two about equal (1.04×)).
* DBLP queries with indexes: MongoDB is faster on year_type_filter, coauthors (1.4× to 5.1×); CouchDB is faster on per_year (2.3×); PostgreSQL (baseline) is faster on 4 of 7 queries (1.5× to 16×).
* Build every secondary index (one after the other): MongoDB 8.1 s, CouchDB 8 min 58 s, PostgreSQL (baseline) 11.2 s (MongoDB, 1.4× faster).
* Disk after compaction: the data: MongoDB 249.68 MB, CouchDB 738.52 MB, PostgreSQL (baseline) 679.39 MB (MongoDB, 2.7× smaller).
* Disk after compaction: data + indexes: MongoDB 303.63 MB, CouchDB 2.14 GB, PostgreSQL (baseline) 788.32 MB (MongoDB, 2.6× smaller).
* DBLP writes with the indexes: PostgreSQL (baseline) is faster on all 3 operations (1.4× to 5.5×).
* 12 of 20 comparisons are uncertain or rest on a single measurement (column Consistency): do not conclude from them alone.

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB | PostgreSQL (baseline) |
|---|---:|---:|---:|
| Workload A | 1,724 [1,724 – 1,724] | 304 [304 – 304] | 2,143 [2,143 – 2,143] |
| Workload B | 5,330 [5,330 – 5,330] | 856 [856 – 856] | 9,419 [9,419 – 9,419] |
| Workload C | 7,154 [7,154 – 7,154] | 1,086 [1,086 – 1,086] | 11,612 [11,612 – 11,612] |
| Workload D | 5,706 [5,706 – 5,706] | 929 [929 – 929] | 9,682 [9,682 – 9,682] |
| Workload E | 1,882 [1,882 – 1,882] | 163 [163 – 163] | 866 [866 – 866] |
| Workload F | 1,390 [1,390 – 1,390] | 246 [246 – 246] | 3,489 [3,489 – 3,489] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB | PostgreSQL (baseline) |
|---|---:|---:|---:|
| Workload A | 1,757 [1,757 – 1,757] | 258 [258 – 258] | 1,585 [1,585 – 1,585] |
| Workload B | 1,762 [1,762 – 1,762] | 245 [245 – 245] | 1,540 [1,540 – 1,540] |
| Workload C | 1,411 [1,411 – 1,411] | 249 [249 – 249] | 1,562 [1,562 – 1,562] |
| Workload D | 1,606 [1,606 – 1,606] | 234 [234 – 234] | 1,547 [1,547 – 1,547] |
| Workload E | 1,594 [1,594 – 1,594] | 236 [236 – 236] | 1,429 [1,429 – 1,429] |
| Workload F | 1,549 [1,549 – 1,549] | 235 [235 – 235] | 1,424 [1,424 – 1,424] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 | PostgreSQL (baseline) avg | PostgreSQL (baseline) p95 | PostgreSQL (baseline) p99 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 189 | 285 | 541 | 1,287 | 1,690 | 3,555 | 132 | 233 | 286 |
| Workload A | UPDATE | 960 | 4,523 | 7,815 | 5,261 | 7,447 | 17,391 | 789 | 3,099 | 9,103 |
| Workload B | READ | 152 | 248 | 430 | 981 | 1,235 | 1,717 | 89 | 131 | 167 |
| Workload B | UPDATE | 784 | 946 | 3,931 | 4,653 | 5,383 | 7,295 | 360 | 430 | 582 |
| Workload C | READ | 135 | 204 | 427 | 915 | 1,096 | 1,385 | 82 | 97 | 134 |
| Workload D | INSERT | 701 | 1,008 | 1,664 | 3,227 | 3,699 | 5,343 | 358 | 419 | 635 |
| Workload D | READ | 143 | 242 | 425 | 957 | 1,212 | 1,714 | 86 | 125 | 156 |
| Workload E | INSERT | 1,146 | 1,511 | 1,766 | 3,485 | 4,183 | 8,775 | 1,201 | 731 | 6,427 |
| Workload E | SCAN | 494 | 700 | 1,038 | 6,250 | 12,015 | 16,335 | 1,147 | 1,970 | 2,297 |
| Workload F | READ | 177 | 263 | 485 | 1,274 | 1,701 | 4,247 | 101 | 137 | 182 |
| Workload F | READ-MODIFY-WRITE | 1,258 | 4,551 | 9,975 | 6,826 | 13,815 | 27,279 | 464 | 532 | 740 |
| Workload F | UPDATE | 1,077 | 3,827 | 9,527 | 5,550 | 12,063 | 24,575 | 362 | 404 | 564 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 100 | 274 µs | 374 µs | 231 µs | 541 µs |
| point_read | CouchDB | primary | 100 | 1.6 ms | 1.9 ms | 1.4 ms | 2.7 ms |
| point_read | PostgreSQL (baseline) | primary | 100 | 184 µs | 243 µs | 123 µs | 282 µs |
| author_search | MongoDB | index | 20 | 400 µs | 861 µs | 303 µs | 1.1 ms |
| author_search | CouchDB | view | 20 | 2.9 ms | 20.2 ms | 2.2 ms | 20.3 ms |
| author_search | PostgreSQL (baseline) | index | 20 | 259 µs | 1.3 ms | 183 µs | 1.4 ms |
| year_type_filter | MongoDB | index | 20 | 2.2 ms | 13.8 ms | 976 µs | 31.2 ms |
| year_type_filter | CouchDB | mango | 20 | 56.4 ms | 413 ms | 19.3 ms | 942 ms |
| year_type_filter | CouchDB | view | 20 | 59.1 ms | 377 ms | 16.0 ms | 845 ms |
| year_type_filter | PostgreSQL (baseline) | index | 20 | 3.0 ms | 26.4 ms | 1.0 ms | 68.2 ms |
| per_year | MongoDB | index | 1 | 734 ms | 734 ms | 734 ms | 734 ms |
| per_year | CouchDB | view | 1 | 30.6 ms | 30.6 ms | 30.6 ms | 30.6 ms |
| per_year | PostgreSQL (baseline) | index | 1 | 70.6 ms | 70.6 ms | 70.6 ms | 70.6 ms |
| top_venues | MongoDB | index | 1 | 1.2 s | 1.2 s | 1.2 s | 1.2 s |
| top_venues | CouchDB | view | 1 | 1.1 s | 1.1 s | 1.1 s | 1.1 s |
| top_venues | PostgreSQL (baseline) | index | 1 | 70.6 ms | 70.6 ms | 70.6 ms | 70.6 ms |
| top_authors | MongoDB | index | 1 | 8.2 s | 8.2 s | 8.2 s | 8.2 s |
| top_authors | CouchDB | view | 1 | 35.7 s | 35.7 s | 35.7 s | 35.7 s |
| top_authors | PostgreSQL (baseline) | index | 1 | 4.7 s | 4.7 s | 4.7 s | 4.7 s |
| coauthors | MongoDB | index | 20 | 568 µs | 1.8 ms | 471 µs | 2.4 ms |
| coauthors | CouchDB | view | 20 | 2.9 ms | 14.2 ms | 2.0 ms | 19.6 ms |
| coauthors | PostgreSQL (baseline) | index | 20 | 14.3 ms | 15.6 ms | 14.0 ms | 16.6 ms |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 181.6 s | 679.63 MB | 679.65 MB |
| type_year | CouchDB | mango | 57.8 s | 217.67 MB | 217.69 MB |
| type_year | CouchDB | view | 110.9 s | 176.53 MB | 176.53 MB |
| venue | CouchDB | view | 84.3 s | 155.21 MB | 155.21 MB |
| year | CouchDB | view | 103.7 s | 173.07 MB | 173.08 MB |
| author | MongoDB | author_1 | 5.1 s | 42.43 MB | 42.43 MB |
| type_year | MongoDB | type_1_year_1 | 1.6 s | 5.94 MB | 5.94 MB |
| year | MongoDB | year_1 | 1.4 s | 5.58 MB | 5.58 MB |
| author | PostgreSQL (baseline) | authors_gin | 9.4 s | 87.05 MB | 87.05 MB |
| type_year | PostgreSQL (baseline) | type_year_btree | 0.8 s | 7.15 MB | 7.15 MB |
| venue | PostgreSQL (baseline) | venue_btree | 0.6 s | 7.75 MB | 7.75 MB |
| year | PostgreSQL (baseline) | year_btree | 0.4 s | 6.98 MB | 6.98 MB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 249.68 MB | _id 21.67 MB, data 228.00 MB |
| MongoDB | data + indexes | 303.63 MB | _id 21.67 MB, author (author_1) 42.43 MB, data 228.00 MB, type_year (type_1_year_1) 5.94 MB, year (year_1) 5.58 MB |
| CouchDB | data only | 738.52 MB | data 738.52 MB |
| CouchDB | data + indexes | 2.14 GB | author (view) 679.65 MB, data 738.58 MB, type_year (mango) 217.69 MB, type_year (view) 176.53 MB, venue (view) 155.21 MB, year (view) 173.08 MB |
| PostgreSQL (baseline) | data only | 679.39 MB | _id 61.38 MB, data 618.00 MB |
| PostgreSQL (baseline) | data + indexes | 788.32 MB | _id 61.38 MB, author (authors_gin) 87.05 MB, data 618.00 MB, type_year (type_year_btree) 7.15 MB, venue (venue_btree) 7.75 MB, year (year_btree) 6.98 MB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 96.8 ms | 43.7 ms | 25.3 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 86.6 ms + 964 ms refresh | 272 ms + 593 ms refresh | 238 ms + 539 ms refresh |
| PostgreSQL (baseline) | without | – | – | – |
| PostgreSQL (baseline) | with | 36.8 ms | 31.0 ms | 4.6 ms |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-12-18T20:43:28+01:00 | 2026-12-19T06:25:07+01:00 |
| part | ycsb | dblp |
| mode | custom | custom |
| config | bench/presets/sizes/1m.toml | bench/presets/sizes/1m.toml |
| databases | mongodb couchdb postgres | mongodb couchdb postgres |
| workloads | workloada workloadb workloadc workloadd workloade workloadf |  |
| records | 1000000 |  |
| operations | 100000 |  |
| threads | 1 |  |
| repetitions | 1 | 1 |
| cache | warm |  |
| drop_caches | False | False |
| git_commit | bbc4b41 | bbc4b41 |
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
| postgres_image | postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73 | postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73 |
| postgres_cpuset | 4-5 | 4-5 |
| postgres_memory_bytes | 4294967296 | 4294967296 |
| client_image | sha256:e01787aee2fe240433ddd5bf291ceb8bf07edd6d52e6a86a380562449998cc26 | sha256:e01787aee2fe240433ddd5bf291ceb8bf07edd6d52e6a86a380562449998cc26 |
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
| scan_repetitions |  | 1 |
| write_repetitions |  | 1 |
| write_batch |  | 1000 |
| cold_repetitions |  | 1 |
| compaction |  | False |
| ingest |  | False |
| seed |  | 415 |

## How to read this report

* **Median**: the middle value of the measurements: half are below, half above. The value to compare: one slow measurement does not move it, unlike the mean.
* **p95**: 95% of the measurements are below it: the slow case.
* **[min – max]**: the spread of the repetitions.
* **Better**: the database with the best median (higher throughput, shorter time, smaller size) and its margin over the runner-up: their larger median divided by the smaller one. Below 5% the top two are reported as about equal.
* **Consistency**: whether the better database is better measurement by measurement, not only on the median. A DBLP query run with many parameters (20 authors, 100 keys...) is compared parameter by parameter, each by its median over the repetitions: "20/20 parameters" means the same database won for each. Otherwise (YCSB, aggregations) the repetitions are compared: "ranges apart" means every measurement of the winner beats every measurement of the others. clear: always the same winner; mostly: at least 80% of the parameters; uncertain: less, or overlapping ranges: no conclusion; single measurement: nothing to compare, more repetitions are needed.
* **With indexes**: each database at its best: for a DBLP query, the fastest of the variants it was measured with (in brackets), among: index (MongoDB and PostgreSQL secondary indexes), mango (CouchDB Mango query with a JSON index), view (CouchDB MapReduce view), primary (the _id index of MongoDB and CouchDB, and the primary key of PostgreSQL). The time to build those indexes and their size are in "what the indexes cost": put them next to the query times.
* **Without secondary indexes**: noindex: the databases read every document. It shows what an index brings more than it compares the databases.
* **Cold cache**: right after a restart of the database: its own caches are empty; the operating system may still hold the files in memory unless drop_caches is set.
* **Writes**: MongoDB and PostgreSQL maintain their indexes during the write; CouchDB updates its views when they are next read: for CouchDB, the time of the write and of the view refresh are added.
* **YCSB**: one client thread: the throughput is about the inverse of the latency of one operation. Each workload starts from a freshly loaded database.

Rules:

1. Compare only numbers of the same run: same machine, same settings.
2. A difference smaller than the spread between repetitions (consistency uncertain) is not a difference.
3. Put each query time next to the cost of its index (build time, disk, writes).
4. Say what was not measured: one client thread, one machine, one node.

## Files and deeper analyses

* `report.html`: this report
* `report.md`: the same in Markdown, charts in charts/
* `2026-12-18_20-43-28.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-12-18_20-43-28_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
