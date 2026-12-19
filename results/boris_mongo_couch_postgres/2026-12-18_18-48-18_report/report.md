# MongoDB, CouchDB and PostgreSQL (baseline): run 2026-12-18_18-48-18

custom mode · started 2026-12-18 18:48 · YCSB + DBLP · YCSB 10,000 records, 100,000 operations, 1 repetition · DBLP 10,000 documents, 1 repetition

## ! Usable for the report: yes, with reservations

* YCSB: 1 repetition, too few to see how much the numbers vary (3 or more)
* DBLP: 1 repetition, too few to see how much the numbers vary (3 or more)
* DBLP: a random sample of 10,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 3,165 ops/s | 371 ops/s | 4,482 ops/s | PostgreSQL (baseline), 1.4× higher | single measurement |
| Workload B: 95% reads, 5% updates | 6,185 ops/s | 985 ops/s | 10,156 ops/s | PostgreSQL (baseline), 1.6× higher | single measurement |
| Workload C: 100% reads | 7,433 ops/s | 1,231 ops/s | 12,006 ops/s | PostgreSQL (baseline), 1.6× higher | single measurement |
| Workload D: 95% reads of the latest records, 5% inserts | 5,989 ops/s | 1,040 ops/s | 10,125 ops/s | PostgreSQL (baseline), 1.7× higher | single measurement |
| Workload E: 95% short scans, 5% inserts | 2,266 ops/s | 170 ops/s | 945 ops/s | MongoDB, 2.4× higher | single measurement |
| Workload F: 50% reads, 50% read-modify-writes | 2,621 ops/s | 318 ops/s | 3,956 ops/s | PostgreSQL (baseline), 1.5× higher | single measurement |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Insert 10,000 records (every load of the run) | 1,468 ops/s | 318 ops/s | 2,175 ops/s | PostgreSQL (baseline), 1.5× higher | clear (6 vs 12 measurements, ranges apart) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| point_read: the document with a given key | 336 µs (primary) | 1.5 ms (primary) | 162 µs (primary) | PostgreSQL (baseline), 2.1× faster | mostly (99/100 parameters) |
| author_search: the publications of an author | 366 µs (index) | 2.0 ms (view) | 175 µs (index) | PostgreSQL (baseline), 2.1× faster | clear (20/20 parameters) |
| year_type_filter: the publications of a type between two years | 1.5 ms (index) | 24.7 ms (view) | 2.0 ms (index) | MongoDB, 1.3× faster | mostly (19/20 parameters) |
| per_year: number of publications per year | 10.0 ms (index) | 8.1 ms (view) | 2.8 ms (index) | PostgreSQL (baseline), 2.9× faster | single measurement |
| top_venues: the 20 venues with most publications | 15.5 ms (index) | 79.4 ms (view) | 4.2 ms (index) | PostgreSQL (baseline), 3.7× faster | single measurement |
| top_authors: the 20 authors with most publications | 41.9 ms (index) | 585 ms (view) | 56.0 ms (index) | MongoDB, 1.3× faster | single measurement |
| coauthors: the co-authors of an author | 506 µs (index) | 2.1 ms (view) | 473 µs (index) | PostgreSQL (baseline), 1.1× faster | uncertain (13/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---:|
| Build every secondary index (one after the other) | 0.1 s (3 indexes) | 4.5 s (5 indexes) | 0.1 s (4 indexes) | top two about equal (1.04×) | – |
| Disk after compaction: the data | 2.69 MB | 7.00 MB | 6.82 MB | MongoDB, 2.5× smaller | – |
| Disk after compaction: data + indexes | 3.51 MB | 23.05 MB | 9.85 MB | MongoDB, 2.8× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Insert 1,000 documents | 26.4 ms | 679 ms (write + view refresh) | 35.6 ms | MongoDB, 1.3× faster | single measurement |
| Update 1,000 documents | 43.4 ms | 780 ms (write + view refresh) | 57.7 ms | MongoDB, 1.3× faster | single measurement |
| Delete 1,000 documents | 19.1 ms | 498 ms (write + view refresh) | 5.7 ms | PostgreSQL (baseline), 3.3× faster | single measurement |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on workload E (2.4×); PostgreSQL (baseline) has the higher throughput on 5 of 6 workloads (1.4× to 1.7×).
* Insert 10,000 records (every load of the run): MongoDB 1,468 ops/s, CouchDB 318 ops/s, PostgreSQL (baseline) 2,175 ops/s (PostgreSQL (baseline), 1.5× higher).
* DBLP queries with indexes: MongoDB is faster on top_authors, year_type_filter (1.3× to 1.3×); PostgreSQL (baseline) is faster on 5 of 7 queries (1.1× to 3.7×).
* Build every secondary index (one after the other): MongoDB 0.1 s, CouchDB 4.5 s, PostgreSQL (baseline) 0.1 s (top two about equal (1.04×)).
* Disk after compaction: the data: MongoDB 2.69 MB, CouchDB 7.00 MB, PostgreSQL (baseline) 6.82 MB (MongoDB, 2.5× smaller).
* Disk after compaction: data + indexes: MongoDB 3.51 MB, CouchDB 23.05 MB, PostgreSQL (baseline) 9.85 MB (MongoDB, 2.8× smaller).
* DBLP writes with the indexes: MongoDB is faster on update, insert (1.3× to 1.3×); PostgreSQL (baseline) is faster on delete (3.3×).
* 13 of 20 comparisons are uncertain or rest on a single measurement (column Consistency): do not conclude from them alone.

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB | PostgreSQL (baseline) |
|---|---:|---:|---:|
| Workload A | 3,165 [3,165 – 3,165] | 371 [371 – 371] | 4,482 [4,482 – 4,482] |
| Workload B | 6,185 [6,185 – 6,185] | 985 [985 – 985] | 10,156 [10,156 – 10,156] |
| Workload C | 7,433 [7,433 – 7,433] | 1,231 [1,231 – 1,231] | 12,006 [12,006 – 12,006] |
| Workload D | 5,989 [5,989 – 5,989] | 1,040 [1,040 – 1,040] | 10,125 [10,125 – 10,125] |
| Workload E | 2,266 [2,266 – 2,266] | 170 [170 – 170] | 945 [945 – 945] |
| Workload F | 2,621 [2,621 – 2,621] | 318 [318 – 318] | 3,956 [3,956 – 3,956] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB | PostgreSQL (baseline) |
|---|---:|---:|---:|
| Workload A | 1,461 [1,461 – 1,461] | 315 [315 – 315] | 2,174 [2,174 – 2,174] |
| Workload B | 1,485 [1,485 – 1,485] | 318 [318 – 318] | 2,112 [2,112 – 2,112] |
| Workload C | 1,468 [1,468 – 1,468] | 317 [317 – 317] | 2,232 [2,232 – 2,232] |
| Workload D | 1,453 [1,453 – 1,453] | 317 [317 – 317] | 2,147 [2,147 – 2,147] |
| Workload E | 1,468 [1,468 – 1,468] | 318 [318 – 318] | 2,254 [2,254 – 2,254] |
| Workload F | 1,469 [1,469 – 1,469] | 321 [321 – 321] | 2,175 [2,175 – 2,175] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 | PostgreSQL (baseline) avg | PostgreSQL (baseline) p95 | PostgreSQL (baseline) p99 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 165 | 249 | 495 | 1,065 | 1,450 | 2,006 | 100 | 143 | 184 |
| Workload A | UPDATE | 456 | 796 | 1,033 | 4,315 | 6,231 | 7,995 | 338 | 398 | 520 |
| Workload B | READ | 138 | 234 | 459 | 860 | 1,033 | 1,419 | 82 | 120 | 144 |
| Workload B | UPDATE | 522 | 854 | 1,206 | 3,875 | 4,371 | 6,523 | 338 | 390 | 536 |
| Workload C | READ | 130 | 191 | 429 | 806 | 916 | 1,237 | 80 | 91 | 128 |
| Workload D | INSERT | 582 | 990 | 1,532 | 2,913 | 3,241 | 5,395 | 343 | 395 | 565 |
| Workload D | READ | 140 | 235 | 416 | 852 | 1,027 | 1,459 | 82 | 120 | 144 |
| Workload E | INSERT | 926 | 1,457 | 1,655 | 3,358 | 5,327 | 13,591 | 531 | 685 | 805 |
| Workload E | SCAN | 410 | 565 | 866 | 6,001 | 11,999 | 15,407 | 1,080 | 1,882 | 2,167 |
| Workload F | READ | 157 | 228 | 399 | 1,055 | 1,426 | 1,976 | 89 | 124 | 163 |
| Workload F | READ-MODIFY-WRITE | 600 | 918 | 1,431 | 5,228 | 7,635 | 9,535 | 410 | 478 | 597 |
| Workload F | UPDATE | 439 | 729 | 1,003 | 4,168 | 6,111 | 7,851 | 319 | 363 | 440 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 100 | 336 µs | 390 µs | 243 µs | 482 µs |
| point_read | CouchDB | primary | 100 | 1.5 ms | 1.7 ms | 1.3 ms | 3.5 ms |
| point_read | PostgreSQL (baseline) | primary | 100 | 162 µs | 236 µs | 123 µs | 1.4 ms |
| author_search | MongoDB | index | 20 | 366 µs | 407 µs | 296 µs | 414 µs |
| author_search | CouchDB | view | 20 | 2.0 ms | 2.3 ms | 1.9 ms | 2.8 ms |
| author_search | PostgreSQL (baseline) | index | 20 | 175 µs | 252 µs | 134 µs | 300 µs |
| year_type_filter | MongoDB | index | 20 | 1.5 ms | 3.1 ms | 1.1 ms | 4.5 ms |
| year_type_filter | CouchDB | mango | 20 | 27.7 ms | 61.6 ms | 12.3 ms | 108 ms |
| year_type_filter | CouchDB | view | 20 | 24.7 ms | 71.1 ms | 11.7 ms | 110 ms |
| year_type_filter | PostgreSQL (baseline) | index | 20 | 2.0 ms | 8.9 ms | 1.1 ms | 12.3 ms |
| per_year | MongoDB | index | 1 | 10.0 ms | 10.0 ms | 10.0 ms | 10.0 ms |
| per_year | CouchDB | view | 1 | 8.1 ms | 8.1 ms | 8.1 ms | 8.1 ms |
| per_year | PostgreSQL (baseline) | index | 1 | 2.8 ms | 2.8 ms | 2.8 ms | 2.8 ms |
| top_venues | MongoDB | index | 1 | 15.5 ms | 15.5 ms | 15.5 ms | 15.5 ms |
| top_venues | CouchDB | view | 1 | 79.4 ms | 79.4 ms | 79.4 ms | 79.4 ms |
| top_venues | PostgreSQL (baseline) | index | 1 | 4.2 ms | 4.2 ms | 4.2 ms | 4.2 ms |
| top_authors | MongoDB | index | 1 | 41.9 ms | 41.9 ms | 41.9 ms | 41.9 ms |
| top_authors | CouchDB | view | 1 | 585 ms | 585 ms | 585 ms | 585 ms |
| top_authors | PostgreSQL (baseline) | index | 1 | 56.0 ms | 56.0 ms | 56.0 ms | 56.0 ms |
| coauthors | MongoDB | index | 20 | 506 µs | 599 µs | 439 µs | 732 µs |
| coauthors | CouchDB | view | 20 | 2.1 ms | 2.9 ms | 1.9 ms | 4.8 ms |
| coauthors | PostgreSQL (baseline) | index | 20 | 473 µs | 594 µs | 431 µs | 694 µs |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 1.4 s | 7.84 MB | 7.84 MB |
| type_year | CouchDB | mango | 0.6 s | 1.95 MB | 1.95 MB |
| type_year | CouchDB | view | 0.9 s | 1.85 MB | 1.85 MB |
| venue | CouchDB | view | 0.8 s | 2.15 MB | 2.15 MB |
| year | CouchDB | view | 0.9 s | 2.21 MB | 2.21 MB |
| author | MongoDB | author_1 | 0.1 s | 655.36 kB | 655.36 kB |
| type_year | MongoDB | type_1_year_1 | 0.0 s | 94.21 kB | 94.21 kB |
| year | MongoDB | year_1 | 0.0 s | 73.73 kB | 73.73 kB |
| author | PostgreSQL (baseline) | authors_gin | 0.1 s | 2.65 MB | 2.65 MB |
| type_year | PostgreSQL (baseline) | type_year_btree | 0.0 s | 98.30 kB | 98.30 kB |
| venue | PostgreSQL (baseline) | venue_btree | 0.0 s | 196.61 kB | 196.61 kB |
| year | PostgreSQL (baseline) | year_btree | 0.0 s | 90.11 kB | 90.11 kB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 2.69 MB | _id 258.05 kB, data 2.43 MB |
| MongoDB | data + indexes | 3.51 MB | _id 258.05 kB, author (author_1) 655.36 kB, data 2.43 MB, type_year (type_1_year_1) 94.21 kB, year (year_1) 73.73 kB |
| CouchDB | data only | 7.00 MB | data 7.00 MB |
| CouchDB | data + indexes | 23.05 MB | author (view) 7.84 MB, data 7.06 MB, type_year (mango) 1.95 MB, type_year (view) 1.85 MB, venue (view) 2.15 MB, year (view) 2.21 MB |
| PostgreSQL (baseline) | data only | 6.82 MB | _id 638.98 kB, data 6.18 MB |
| PostgreSQL (baseline) | data + indexes | 9.85 MB | _id 638.98 kB, author (authors_gin) 2.65 MB, data 6.18 MB, type_year (type_year_btree) 98.30 kB, venue (venue_btree) 196.61 kB, year (year_btree) 90.11 kB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 26.4 ms | 43.4 ms | 19.1 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 82.9 ms + 597 ms refresh | 245 ms + 536 ms refresh | 197 ms + 301 ms refresh |
| PostgreSQL (baseline) | without | – | – | – |
| PostgreSQL (baseline) | with | 35.6 ms | 57.7 ms | 5.7 ms |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-12-18T18:48:18+01:00 | 2026-12-18T19:23:43+01:00 |
| part | ycsb | dblp |
| mode | custom | custom |
| config | bench/presets/sizes/10k.toml | bench/presets/sizes/10k.toml |
| databases | mongodb couchdb postgres | mongodb couchdb postgres |
| workloads | workloada workloadb workloadc workloadd workloade workloadf |  |
| records | 10000 |  |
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
| jsonl |  | dblp-random-10000.jsonl |
| jsonl_sha256 |  | 28f4d0549db637531bd32f9a36b0952ef805ebe4aaea72350464b3aafe20570a |
| documents |  | 10000 |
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
* `2026-12-18_18-48-18.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-12-18_18-48-18_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
