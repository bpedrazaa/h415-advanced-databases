# MongoDB, CouchDB and PostgreSQL (baseline): run 2026-12-18_19-24-23

custom mode · started 2026-12-18 19:24 · YCSB + DBLP · YCSB 100,000 records, 100,000 operations, 1 repetition · DBLP 100,000 documents, 1 repetition

## ! Usable for the report: yes, with reservations

* YCSB: 1 repetition, too few to see how much the numbers vary (3 or more)
* DBLP: 1 repetition, too few to see how much the numbers vary (3 or more)
* DBLP: a random sample of 100,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 2,481 ops/s | 349 ops/s | 3,982 ops/s | PostgreSQL (baseline), 1.6× higher | single measurement |
| Workload B: 95% reads, 5% updates | 5,992 ops/s | 928 ops/s | 9,525 ops/s | PostgreSQL (baseline), 1.6× higher | single measurement |
| Workload C: 100% reads | 7,440 ops/s | 1,181 ops/s | 11,233 ops/s | PostgreSQL (baseline), 1.5× higher | single measurement |
| Workload D: 95% reads of the latest records, 5% inserts | 5,731 ops/s | 993 ops/s | 9,603 ops/s | PostgreSQL (baseline), 1.7× higher | single measurement |
| Workload E: 95% short scans, 5% inserts | 2,081 ops/s | 169 ops/s | 927 ops/s | MongoDB, 2.2× higher | single measurement |
| Workload F: 50% reads, 50% read-modify-writes | 2,064 ops/s | 290 ops/s | 3,584 ops/s | PostgreSQL (baseline), 1.7× higher | single measurement |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Insert 100,000 records (every load of the run) | 1,877 ops/s | 298 ops/s | 2,089 ops/s | PostgreSQL (baseline), 1.1× higher | uncertain (6 vs 12 measurements, ranges overlap) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| point_read: the document with a given key | 279 µs (primary) | 1.5 ms (primary) | 158 µs (primary) | PostgreSQL (baseline), 1.8× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 340 µs (index) | 2.1 ms (view) | 165 µs (index) | PostgreSQL (baseline), 2.1× faster | clear (20/20 parameters) |
| year_type_filter: the publications of a type between two years | 2.0 ms (index) | 39.1 ms (view) | 2.7 ms (index) | MongoDB, 1.4× faster | mostly (17/20 parameters) |
| per_year: number of publications per year | 74.0 ms (index) | 16.7 ms (view) | 7.8 ms (index) | PostgreSQL (baseline), 2.1× faster | single measurement |
| top_venues: the 20 venues with most publications | 123 ms (index) | 398 ms (view) | 11.4 ms (index) | PostgreSQL (baseline), 11× faster | single measurement |
| top_authors: the 20 authors with most publications | 491 ms (index) | 5.2 s (view) | 573 ms (index) | MongoDB, 1.2× faster | single measurement |
| coauthors: the co-authors of an author | 503 µs (index) | 2.4 ms (view) | 1.9 ms (index) | MongoDB, 3.9× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---:|
| Build every secondary index (one after the other) | 0.7 s (3 indexes) | 50.0 s (5 indexes) | 1.0 s (4 indexes) | MongoDB, 1.4× faster | – |
| Disk after compaction: the data | 26.94 MB | 73.19 MB | 67.87 MB | MongoDB, 2.5× smaller | – |
| Disk after compaction: data + indexes | 33.42 MB | 221.78 MB | 91.85 MB | MongoDB, 2.7× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Insert 1,000 documents | 37.7 ms | 881 ms (write + view refresh) | 34.1 ms | PostgreSQL (baseline), 1.1× faster | single measurement |
| Update 1,000 documents | 43.2 ms | 766 ms (write + view refresh) | 31.4 ms | PostgreSQL (baseline), 1.4× faster | single measurement |
| Delete 1,000 documents | 21.2 ms | 635 ms (write + view refresh) | 4.8 ms | PostgreSQL (baseline), 4.4× faster | single measurement |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on workload E (2.2×); PostgreSQL (baseline) has the higher throughput on 5 of 6 workloads (1.5× to 1.7×).
* Insert 100,000 records (every load of the run): MongoDB 1,877 ops/s, CouchDB 298 ops/s, PostgreSQL (baseline) 2,089 ops/s (PostgreSQL (baseline), 1.1× higher).
* DBLP queries with indexes: MongoDB is faster on top_authors, year_type_filter, coauthors (1.2× to 3.9×); PostgreSQL (baseline) is faster on 4 of 7 queries (1.8× to 11×).
* Build every secondary index (one after the other): MongoDB 0.7 s, CouchDB 50.0 s, PostgreSQL (baseline) 1.0 s (MongoDB, 1.4× faster).
* Disk after compaction: the data: MongoDB 26.94 MB, CouchDB 73.19 MB, PostgreSQL (baseline) 67.87 MB (MongoDB, 2.5× smaller).
* Disk after compaction: data + indexes: MongoDB 33.42 MB, CouchDB 221.78 MB, PostgreSQL (baseline) 91.85 MB (MongoDB, 2.7× smaller).
* DBLP writes with the indexes: PostgreSQL (baseline) is faster on all 3 operations (1.1× to 4.4×).
* 13 of 20 comparisons are uncertain or rest on a single measurement (column Consistency): do not conclude from them alone.

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB | PostgreSQL (baseline) |
|---|---:|---:|---:|
| Workload A | 2,481 [2,481 – 2,481] | 349 [349 – 349] | 3,982 [3,982 – 3,982] |
| Workload B | 5,992 [5,992 – 5,992] | 928 [928 – 928] | 9,525 [9,525 – 9,525] |
| Workload C | 7,440 [7,440 – 7,440] | 1,181 [1,181 – 1,181] | 11,233 [11,233 – 11,233] |
| Workload D | 5,731 [5,731 – 5,731] | 993 [993 – 993] | 9,603 [9,603 – 9,603] |
| Workload E | 2,081 [2,081 – 2,081] | 169 [169 – 169] | 927 [927 – 927] |
| Workload F | 2,064 [2,064 – 2,064] | 290 [290 – 290] | 3,584 [3,584 – 3,584] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB | PostgreSQL (baseline) |
|---|---:|---:|---:|
| Workload A | 1,871 [1,871 – 1,871] | 299 [299 – 299] | 2,198 [2,198 – 2,198] |
| Workload B | 1,938 [1,938 – 1,938] | 284 [284 – 284] | 2,224 [2,224 – 2,224] |
| Workload C | 1,883 [1,883 – 1,883] | 296 [296 – 296] | 2,028 [2,028 – 2,028] |
| Workload D | 1,916 [1,916 – 1,916] | 303 [303 – 303] | 2,150 [2,150 – 2,150] |
| Workload E | 1,776 [1,776 – 1,776] | 290 [290 – 290] | 2,022 [2,022 – 2,022] |
| Workload F | 1,870 [1,870 – 1,870] | 304 [304 – 304] | 1,513 [1,513 – 1,513] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 | PostgreSQL (baseline) avg | PostgreSQL (baseline) p95 | PostgreSQL (baseline) p99 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 177 | 260 | 515 | 1,118 | 1,514 | 2,042 | 108 | 152 | 190 |
| Workload A | UPDATE | 622 | 831 | 5,107 | 4,588 | 6,799 | 8,271 | 385 | 518 | 720 |
| Workload B | READ | 143 | 242 | 427 | 905 | 1,112 | 1,459 | 84 | 119 | 150 |
| Workload B | UPDATE | 538 | 898 | 1,369 | 4,162 | 4,687 | 7,003 | 425 | 393 | 504 |
| Workload C | READ | 130 | 190 | 425 | 841 | 960 | 1,174 | 85 | 102 | 140 |
| Workload D | INSERT | 744 | 1,000 | 1,646 | 3,070 | 3,445 | 5,675 | 403 | 418 | 633 |
| Workload D | READ | 140 | 237 | 431 | 891 | 1,093 | 1,407 | 84 | 123 | 150 |
| Workload E | INSERT | 946 | 1,468 | 1,692 | 3,939 | 9,591 | 14,079 | 615 | 698 | 834 |
| Workload E | SCAN | 450 | 619 | 915 | 6,014 | 11,927 | 15,231 | 1,098 | 1,906 | 2,175 |
| Workload F | READ | 164 | 240 | 439 | 1,116 | 1,522 | 2,031 | 94 | 131 | 182 |
| Workload F | READ-MODIFY-WRITE | 795 | 1,070 | 6,071 | 5,742 | 8,455 | 16,031 | 457 | 573 | 1,136 |
| Workload F | UPDATE | 631 | 842 | 5,695 | 4,620 | 6,963 | 14,495 | 361 | 452 | 965 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 100 | 279 µs | 394 µs | 230 µs | 521 µs |
| point_read | CouchDB | primary | 100 | 1.5 ms | 1.7 ms | 1.3 ms | 3.5 ms |
| point_read | PostgreSQL (baseline) | primary | 100 | 158 µs | 240 µs | 119 µs | 294 µs |
| author_search | MongoDB | index | 20 | 340 µs | 439 µs | 302 µs | 440 µs |
| author_search | CouchDB | view | 20 | 2.1 ms | 2.3 ms | 1.9 ms | 2.4 ms |
| author_search | PostgreSQL (baseline) | index | 20 | 165 µs | 262 µs | 114 µs | 309 µs |
| year_type_filter | MongoDB | index | 20 | 2.0 ms | 22.7 ms | 1.2 ms | 26.0 ms |
| year_type_filter | CouchDB | mango | 20 | 43.1 ms | 573 ms | 14.3 ms | 607 ms |
| year_type_filter | CouchDB | view | 20 | 39.1 ms | 522 ms | 13.2 ms | 615 ms |
| year_type_filter | PostgreSQL (baseline) | index | 20 | 2.7 ms | 42.9 ms | 1.1 ms | 57.9 ms |
| per_year | MongoDB | index | 1 | 74.0 ms | 74.0 ms | 74.0 ms | 74.0 ms |
| per_year | CouchDB | view | 1 | 16.7 ms | 16.7 ms | 16.7 ms | 16.7 ms |
| per_year | PostgreSQL (baseline) | index | 1 | 7.8 ms | 7.8 ms | 7.8 ms | 7.8 ms |
| top_venues | MongoDB | index | 1 | 123 ms | 123 ms | 123 ms | 123 ms |
| top_venues | CouchDB | view | 1 | 398 ms | 398 ms | 398 ms | 398 ms |
| top_venues | PostgreSQL (baseline) | index | 1 | 11.4 ms | 11.4 ms | 11.4 ms | 11.4 ms |
| top_authors | MongoDB | index | 1 | 491 ms | 491 ms | 491 ms | 491 ms |
| top_authors | CouchDB | view | 1 | 5.2 s | 5.2 s | 5.2 s | 5.2 s |
| top_authors | PostgreSQL (baseline) | index | 1 | 573 ms | 573 ms | 573 ms | 573 ms |
| coauthors | MongoDB | index | 20 | 503 µs | 690 µs | 436 µs | 843 µs |
| coauthors | CouchDB | view | 20 | 2.4 ms | 2.9 ms | 2.0 ms | 2.9 ms |
| coauthors | PostgreSQL (baseline) | index | 20 | 1.9 ms | 2.1 ms | 1.9 ms | 2.7 ms |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 15.6 s | 76.28 MB | 76.28 MB |
| type_year | CouchDB | mango | 5.6 s | 21.16 MB | 21.16 MB |
| type_year | CouchDB | view | 10.3 s | 17.40 MB | 17.40 MB |
| venue | CouchDB | view | 9.0 s | 16.53 MB | 16.53 MB |
| year | CouchDB | view | 9.5 s | 17.15 MB | 17.15 MB |
| author | MongoDB | author_1 | 0.4 s | 5.19 MB | 5.19 MB |
| type_year | MongoDB | type_1_year_1 | 0.1 s | 720.90 kB | 720.90 kB |
| year | MongoDB | year_1 | 0.1 s | 565.25 kB | 565.25 kB |
| author | PostgreSQL (baseline) | authors_gin | 0.8 s | 21.46 MB | 21.46 MB |
| type_year | PostgreSQL (baseline) | type_year_btree | 0.1 s | 753.66 kB | 753.66 kB |
| venue | PostgreSQL (baseline) | venue_btree | 0.1 s | 1.04 MB | 1.04 MB |
| year | PostgreSQL (baseline) | year_btree | 0.0 s | 720.90 kB | 720.90 kB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 26.94 MB | _id 2.25 MB, data 24.69 MB |
| MongoDB | data + indexes | 33.42 MB | _id 2.25 MB, author (author_1) 5.19 MB, data 24.69 MB, type_year (type_1_year_1) 720.90 kB, year (year_1) 565.25 kB |
| CouchDB | data only | 73.19 MB | data 73.19 MB |
| CouchDB | data + indexes | 221.78 MB | author (view) 76.28 MB, data 73.25 MB, type_year (mango) 21.16 MB, type_year (view) 17.40 MB, venue (view) 16.53 MB, year (view) 17.15 MB |
| PostgreSQL (baseline) | data only | 67.87 MB | _id 6.14 MB, data 61.73 MB |
| PostgreSQL (baseline) | data + indexes | 91.85 MB | _id 6.14 MB, author (authors_gin) 21.46 MB, data 61.73 MB, type_year (type_year_btree) 753.66 kB, venue (venue_btree) 1.04 MB, year (year_btree) 720.90 kB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 37.7 ms | 43.2 ms | 21.2 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 82.5 ms + 798 ms refresh | 266 ms + 500 ms refresh | 258 ms + 377 ms refresh |
| PostgreSQL (baseline) | without | – | – | – |
| PostgreSQL (baseline) | with | 34.1 ms | 31.4 ms | 4.8 ms |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-12-18T19:24:23+01:00 | 2026-12-18T20:41:41+01:00 |
| part | ycsb | dblp |
| mode | custom | custom |
| config | bench/presets/sizes/100k.toml | bench/presets/sizes/100k.toml |
| databases | mongodb couchdb postgres | mongodb couchdb postgres |
| workloads | workloada workloadb workloadc workloadd workloade workloadf |  |
| records | 100000 |  |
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
| jsonl |  | dblp-random-100000.jsonl |
| jsonl_sha256 |  | 14c697e74e8fc7c5c6db2ead8309831fd1983465e06dcb0c523222eb92c17fc6 |
| documents |  | 100000 |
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
* `2026-12-18_19-24-23.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-12-18_19-24-23_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
