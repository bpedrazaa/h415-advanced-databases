# MongoDB, CouchDB and PostgreSQL (baseline): run 2026-12-18_18-15-46

custom mode · started 2026-12-18 18:15 · YCSB + DBLP · YCSB 1,000 records, 100,000 operations, 1 repetition · DBLP 1,000 documents, 1 repetition

## ! Usable for the report: yes, with reservations

* YCSB: 1 repetition, too few to see how much the numbers vary (3 or more)
* DBLP: 1 repetition, too few to see how much the numbers vary (3 or more)
* DBLP: a random sample of 1,000 documents, not the complete data

## At a glance

**YCSB, run phase: throughput**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Workload A: 50% reads, 50% updates | 3,101 ops/s | 371 ops/s | 4,402 ops/s | PostgreSQL (baseline), 1.4× higher | single measurement |
| Workload B: 95% reads, 5% updates | 6,225 ops/s | 992 ops/s | 10,106 ops/s | PostgreSQL (baseline), 1.6× higher | single measurement |
| Workload C: 100% reads | 7,506 ops/s | 1,275 ops/s | 12,050 ops/s | PostgreSQL (baseline), 1.6× higher | single measurement |
| Workload D: 95% reads of the latest records, 5% inserts | 6,027 ops/s | 1,056 ops/s | 10,150 ops/s | PostgreSQL (baseline), 1.7× higher | single measurement |
| Workload E: 95% short scans, 5% inserts | 2,391 ops/s | 168 ops/s | 958 ops/s | MongoDB, 2.5× higher | single measurement |
| Workload F: 50% reads, 50% read-modify-writes | 2,649 ops/s | 301 ops/s | 3,935 ops/s | PostgreSQL (baseline), 1.5× higher | single measurement |

**YCSB, load phase: throughput**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Insert 1,000 records (every load of the run) | 647 ops/s | 284 ops/s | 1,301 ops/s | PostgreSQL (baseline), 2.0× higher | clear (6 vs 12 measurements, ranges apart) |

**DBLP queries with indexes (warm cache)**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| point_read: the document with a given key | 279 µs (primary) | 1.5 ms (primary) | 165 µs (primary) | PostgreSQL (baseline), 1.7× faster | clear (100/100 parameters) |
| author_search: the publications of an author | 329 µs (index) | 1.9 ms (view) | 212 µs (index) | PostgreSQL (baseline), 1.6× faster | mostly (19/20 parameters) |
| year_type_filter: the publications of a type between two years | 1.0 ms (index) | 17.3 ms (mango) | 1.6 ms (index) | MongoDB, 1.6× faster | clear (5/5 parameters) |
| per_year: number of publications per year | 1.9 ms (index) | 4.3 ms (view) | 420 µs (index) | PostgreSQL (baseline), 4.4× faster | single measurement |
| top_venues: the 20 venues with most publications | 3.2 ms (index) | 16.5 ms (view) | 710 µs (index) | PostgreSQL (baseline), 4.6× faster | single measurement |
| top_authors: the 20 authors with most publications | 5.2 ms (index) | 56.5 ms (view) | 8.1 ms (index) | MongoDB, 1.6× faster | single measurement |
| coauthors: the co-authors of an author | 497 µs (index) | 2.0 ms (view) | 287 µs (index) | PostgreSQL (baseline), 1.7× faster | clear (20/20 parameters) |

**DBLP: what the indexes cost**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---:|
| Build every secondary index (one after the other) | 0.1 s (3 indexes) | 0.7 s (5 indexes) | 0.0 s (4 indexes) | PostgreSQL (baseline), 3.2× faster | – |
| Disk after compaction: the data | 319.49 kB | 623.01 kB | 712.70 kB | MongoDB, 2.0× smaller | – |
| Disk after compaction: data + indexes | 454.66 kB | 1.56 MB | 1.10 MB | MongoDB, 2.4× smaller | – |

**DBLP writes: one batch of documents, with the indexes**

| Compared | MongoDB | CouchDB | PostgreSQL (baseline) | Better | Consistency |
|---|---:|---:|---:|---|---|
| Insert 1,000 documents | 27.0 ms | 558 ms (write + view refresh) | 36.0 ms | MongoDB, 1.3× faster | single measurement |
| Update 1,000 documents | 45.1 ms | 718 ms (write + view refresh) | 30.6 ms | PostgreSQL (baseline), 1.5× faster | single measurement |
| Delete 1,000 documents | 18.3 ms | 373 ms (write + view refresh) | 4.1 ms | PostgreSQL (baseline), 4.4× faster | single measurement |

## Findings

* YCSB, run phase: MongoDB has the higher throughput on workload E (2.5×); PostgreSQL (baseline) has the higher throughput on 5 of 6 workloads (1.4× to 1.7×).
* Insert 1,000 records (every load of the run): MongoDB 647 ops/s, CouchDB 284 ops/s, PostgreSQL (baseline) 1,301 ops/s (PostgreSQL (baseline), 2.0× higher).
* DBLP queries with indexes: MongoDB is faster on top_authors, year_type_filter (1.6× to 1.6×); PostgreSQL (baseline) is faster on 5 of 7 queries (1.6× to 4.6×).
* Build every secondary index (one after the other): MongoDB 0.1 s, CouchDB 0.7 s, PostgreSQL (baseline) 0.0 s (PostgreSQL (baseline), 3.2× faster).
* Disk after compaction: the data: MongoDB 319.49 kB, CouchDB 623.01 kB, PostgreSQL (baseline) 712.70 kB (MongoDB, 2.0× smaller).
* Disk after compaction: data + indexes: MongoDB 454.66 kB, CouchDB 1.56 MB, PostgreSQL (baseline) 1.10 MB (MongoDB, 2.4× smaller).
* DBLP writes with the indexes: MongoDB is faster on insert (1.3×); PostgreSQL (baseline) is faster on update, delete (1.5× to 4.4×).
* 12 of 20 comparisons are uncertain or rest on a single measurement (column Consistency): do not conclude from them alone.

## YCSB in detail

### Throughput, run phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB | PostgreSQL (baseline) |
|---|---:|---:|---:|
| Workload A | 3,101 [3,101 – 3,101] | 371 [371 – 371] | 4,402 [4,402 – 4,402] |
| Workload B | 6,225 [6,225 – 6,225] | 992 [992 – 992] | 10,106 [10,106 – 10,106] |
| Workload C | 7,506 [7,506 – 7,506] | 1,275 [1,275 – 1,275] | 12,050 [12,050 – 12,050] |
| Workload D | 6,027 [6,027 – 6,027] | 1,056 [1,056 – 1,056] | 10,150 [10,150 – 10,150] |
| Workload E | 2,391 [2,391 – 2,391] | 168 [168 – 168] | 958 [958 – 958] |
| Workload F | 2,649 [2,649 – 2,649] | 301 [301 – 301] | 3,935 [3,935 – 3,935] |

### Throughput, load phase

Operations per second, higher is better: median of the repetitions [min – max]. Warm cache.

| Workload | MongoDB | CouchDB | PostgreSQL (baseline) |
|---|---:|---:|---:|
| Workload A | 642 [642 – 642] | 289 [289 – 289] | 1,299 [1,299 – 1,299] |
| Workload B | 645 [645 – 645] | 284 [284 – 284] | 1,290 [1,290 – 1,290] |
| Workload C | 652 [652 – 652] | 283 [283 – 283] | 1,316 [1,316 – 1,316] |
| Workload D | 674 [674 – 674] | 281 [281 – 281] | 1,309 [1,309 – 1,309] |
| Workload E | 637 [637 – 637] | 284 [284 – 284] | 1,255 [1,255 – 1,255] |
| Workload F | 649 [649 – 649] | 283 [283 – 283] | 1,304 [1,304 – 1,304] |

### Latency per operation, run phase

Microseconds per operation, lower is better: average, 95th and 99th percentiles of each repetition, median of the repetitions.

| Workload | Operation | MongoDB avg | MongoDB p95 | MongoDB p99 | CouchDB avg | CouchDB p95 | CouchDB p99 | PostgreSQL (baseline) avg | PostgreSQL (baseline) p95 | PostgreSQL (baseline) p99 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Workload A | READ | 171 | 264 | 521 | 1,056 | 1,393 | 1,955 | 105 | 148 | 186 |
| Workload A | UPDATE | 465 | 817 | 1,099 | 4,319 | 6,295 | 7,919 | 341 | 400 | 521 |
| Workload B | READ | 137 | 231 | 412 | 851 | 1,021 | 1,353 | 82 | 120 | 145 |
| Workload B | UPDATE | 522 | 872 | 1,229 | 3,792 | 4,287 | 6,239 | 337 | 393 | 514 |
| Workload C | READ | 129 | 186 | 429 | 778 | 891 | 1,099 | 79 | 93 | 129 |
| Workload D | INSERT | 589 | 979 | 1,437 | 2,748 | 3,109 | 4,935 | 347 | 401 | 612 |
| Workload D | READ | 139 | 229 | 413 | 845 | 1,018 | 1,349 | 82 | 114 | 146 |
| Workload E | INSERT | 915 | 1,448 | 1,749 | 3,366 | 5,427 | 13,343 | 548 | 686 | 857 |
| Workload E | SCAN | 387 | 529 | 803 | 6,094 | 12,255 | 15,687 | 1,064 | 1,867 | 2,181 |
| Workload F | READ | 150 | 222 | 389 | 1,114 | 1,600 | 3,003 | 89 | 124 | 164 |
| Workload F | READ-MODIFY-WRITE | 599 | 939 | 1,667 | 5,513 | 8,447 | 11,015 | 411 | 481 | 588 |
| Workload F | UPDATE | 446 | 789 | 1,251 | 4,394 | 6,887 | 9,143 | 320 | 363 | 444 |

![ycsb_throughput_run](charts/ycsb_throughput_run.png)

![ycsb_throughput_load](charts/ycsb_throughput_load.png)

![ycsb_latency_p95](charts/ycsb_latency_p95.png)

## DBLP in detail

### Query latency, warm cache

Time of one execution, lower is better. n: executions (parameters × repetitions).

| Query | Database | Variant | n | Median | p95 | Min | Max |
|---|---|---|---:|---:|---:|---:|---:|
| point_read | MongoDB | primary | 100 | 279 µs | 394 µs | 216 µs | 477 µs |
| point_read | CouchDB | primary | 100 | 1.5 ms | 1.9 ms | 1.3 ms | 2.6 ms |
| point_read | PostgreSQL (baseline) | primary | 100 | 165 µs | 220 µs | 130 µs | 338 µs |
| author_search | MongoDB | index | 20 | 329 µs | 421 µs | 259 µs | 453 µs |
| author_search | CouchDB | view | 20 | 1.9 ms | 2.1 ms | 1.7 ms | 2.3 ms |
| author_search | PostgreSQL (baseline) | index | 20 | 212 µs | 269 µs | 144 µs | 287 µs |
| year_type_filter | MongoDB | index | 5 | 1.0 ms | 1.1 ms | 846 µs | 1.1 ms |
| year_type_filter | CouchDB | mango | 5 | 17.3 ms | 21.4 ms | 12.2 ms | 21.4 ms |
| year_type_filter | CouchDB | view | 5 | 18.2 ms | 21.1 ms | 11.5 ms | 21.4 ms |
| year_type_filter | PostgreSQL (baseline) | index | 5 | 1.6 ms | 2.0 ms | 1.2 ms | 2.1 ms |
| per_year | MongoDB | index | 1 | 1.9 ms | 1.9 ms | 1.9 ms | 1.9 ms |
| per_year | CouchDB | view | 1 | 4.3 ms | 4.3 ms | 4.3 ms | 4.3 ms |
| per_year | PostgreSQL (baseline) | index | 1 | 420 µs | 420 µs | 420 µs | 420 µs |
| top_venues | MongoDB | index | 1 | 3.2 ms | 3.2 ms | 3.2 ms | 3.2 ms |
| top_venues | CouchDB | view | 1 | 16.5 ms | 16.5 ms | 16.5 ms | 16.5 ms |
| top_venues | PostgreSQL (baseline) | index | 1 | 710 µs | 710 µs | 710 µs | 710 µs |
| top_authors | MongoDB | index | 1 | 5.2 ms | 5.2 ms | 5.2 ms | 5.2 ms |
| top_authors | CouchDB | view | 1 | 56.5 ms | 56.5 ms | 56.5 ms | 56.5 ms |
| top_authors | PostgreSQL (baseline) | index | 1 | 8.1 ms | 8.1 ms | 8.1 ms | 8.1 ms |
| coauthors | MongoDB | index | 20 | 497 µs | 668 µs | 428 µs | 691 µs |
| coauthors | CouchDB | view | 20 | 2.0 ms | 2.6 ms | 1.8 ms | 4.8 ms |
| coauthors | PostgreSQL (baseline) | index | 20 | 287 µs | 341 µs | 239 µs | 367 µs |

### Index builds

Each index built alone, on the loaded data.

| Index | Database | Implementation | Build time | Size after build | Size after compaction |
|---|---|---|---:|---:|---:|
| author | CouchDB | view | 0.3 s | 457.07 kB | 457.07 kB |
| type_year | CouchDB | mango | 0.1 s | 98.76 kB | 98.76 kB |
| type_year | CouchDB | view | 0.1 s | 95.39 kB | 95.39 kB |
| venue | CouchDB | view | 0.1 s | 113.48 kB | 113.48 kB |
| year | CouchDB | view | 0.1 s | 109.47 kB | 109.47 kB |
| author | MongoDB | author_1 | 0.0 s | 86.02 kB | 86.02 kB |
| type_year | MongoDB | type_1_year_1 | 0.0 s | 24.58 kB | 24.58 kB |
| year | MongoDB | year_1 | 0.0 s | 24.58 kB | 24.58 kB |
| author | PostgreSQL (baseline) | authors_gin | 0.0 s | 286.72 kB | 286.72 kB |
| type_year | PostgreSQL (baseline) | type_year_btree | 0.0 s | 32.77 kB | 32.77 kB |
| venue | PostgreSQL (baseline) | venue_btree | 0.0 s | 49.15 kB | 49.15 kB |
| year | PostgreSQL (baseline) | year_btree | 0.0 s | 16.38 kB | 16.38 kB |

### Disk usage after compaction

Sizes of the files on disk.

| Database | Content | Total | Detail |
|---|---|---:|---|
| MongoDB | data only | 319.49 kB | _id 40.96 kB, data 278.53 kB |
| MongoDB | data + indexes | 454.66 kB | _id 40.96 kB, author (author_1) 86.02 kB, data 278.53 kB, type_year (type_1_year_1) 24.58 kB, year (year_1) 24.58 kB |
| CouchDB | data only | 623.01 kB | data 623.01 kB |
| CouchDB | data + indexes | 1.56 MB | author (view) 457.07 kB, data 684.46 kB, type_year (mango) 98.76 kB, type_year (view) 95.39 kB, venue (view) 113.48 kB, year (view) 109.47 kB |
| PostgreSQL (baseline) | data only | 712.70 kB | _id 90.11 kB, data 622.59 kB |
| PostgreSQL (baseline) | data + indexes | 1.10 MB | _id 90.11 kB, author (authors_gin) 286.72 kB, data 622.59 kB, type_year (type_year_btree) 32.77 kB, venue (venue_btree) 49.15 kB, year (year_btree) 16.38 kB |

### Writes

Time of one batch of documents, median of the repetitions. CouchDB brings its views up to date when they are read: "+ … refresh" is that time, to add to its write time.

| Database | Secondary indexes | Insert | Update | Delete |
|---|---|---:|---:|---:|
| MongoDB | without | – | – | – |
| MongoDB | with | 27.0 ms | 45.1 ms | 18.3 ms |
| CouchDB | without | – | – | – |
| CouchDB | with | 80.8 ms + 477 ms refresh | 228 ms + 490 ms refresh | 182 ms + 191 ms refresh |
| PostgreSQL (baseline) | without | – | – | – |
| PostgreSQL (baseline) | with | 36.0 ms | 30.6 ms | 4.1 ms |

![dblp_query_latency](charts/dblp_query_latency.png)

![dblp_indexes](charts/dblp_indexes.png)

![dblp_writes](charts/dblp_writes.png)

## Conditions of the run

| Key | YCSB | DBLP |
|---|---|---|
| date | 2026-12-18T18:15:46+01:00 | 2026-12-18T18:47:47+01:00 |
| part | ycsb | dblp |
| mode | custom | custom |
| config | bench/presets/sizes/1k.toml | bench/presets/sizes/1k.toml |
| databases | mongodb couchdb postgres | mongodb couchdb postgres |
| workloads | workloada workloadb workloadc workloadd workloade workloadf |  |
| records | 1000 |  |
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
| jsonl |  | dblp-random-1000.jsonl |
| jsonl_sha256 |  | b0cdd2a79155ecad16cdd9d56d847b63551b906682de5c4de76870f2b5ec477f |
| documents |  | 1000 |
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
* `2026-12-18_18-15-46.xlsx`: for Excel, LibreOffice or Google Sheets: the table at a glance, the statistics of every group, every measured value, the conditions
* `data/measurements.csv`: every measured value, one per row, both parts: for pandas or R
* `data/summary.csv`: n, median, p95, min, max, mean, sd of every group of measurements
* `data/comparison.csv`: the table at a glance, with numbers
* `data/conditions.csv`: settings, machine and versions of the run (meta.txt)

Columns of measurements.csv: run_name and mode (of the whole run), then run (directory of the part), part (ycsb, dblp), database, workload (YCSB workload, or DBLP query, index, "writes"), variant (DBLP: primary, noindex, index, mango, view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, compaction, disk, ingest), operation, cache (warm, cold), repetition, sample (DBLP: the parameter), metric, value, unit.

With pandas, without installing it in the project:

```bash
uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('results/2026-12-18_18-15-46_report/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
"
```
