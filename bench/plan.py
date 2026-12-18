"""The steps of a run, in order, with their estimated duration.

A run is a list of tasks (start a database, run a YCSB workload, a DBLP
step, a cold series...). A task may be made of items, the units its client
reports progress on (a YCSB phase, a DBLP query and variant, an index
build...): the runner uses the estimates of the tasks and items to show the
overall progress and the remaining time (bench/progress.py).

The estimates come from the durations measured on the reference machine
(Ryzen 7 7735HS, databases on 2 cores and 4 GB, `performance` profile,
September 2026); costs that depend on the data size scale with the number of
documents. Another machine will differ: the remaining time shown during a
run is corrected by the speed actually observed.
"""

from dataclasses import dataclass, field

from bench.dblp_indexes import (COUCH_MANGO, COUCH_VIEWS, MONGO_INDEXES, POSTGRES_INDEXES,
                                mongo_index_names)
from bench.dblp_queries import QUERIES, CouchDB, MongoDB, Postgres

FULL_DOCUMENTS = 8_777_600
LABELS = {"mongodb": "MongoDB", "couchdb": "CouchDB", "postgres": "PostgreSQL"}

# -- costs, in seconds ----------------------------------------------------------

START_DATABASE = 15        # start one database, stop the other
RESTART = 12               # stop and start again (cold series)
CLIENT = 3                 # start of a client container
JVM = 4                    # start of a YCSB phase (Java)
LOAD_CHECK = 30            # bench.run load when the data is there
REPORT = 20

# YCSB, per record loaded and per operation (100,000 of each, 1 thread).
YCSB_INSERT = {"mongodb": 0.00058, "couchdb": 0.00285, "postgres": 0.0015}
YCSB_OPERATION = {
    # Initial estimates from the earlier smoke run; the tracker adjusts them live.
    "postgres": {"workloada": 0.0008, "workloadc": 0.00012},
    "mongodb": {"workloada": 0.00038, "workloadb": 0.00027, "workloadc": 0.00028,
                "workloadd": 0.00028, "workloade": 0.00054, "workloadf": 0.00056},
    "couchdb": {"workloada": 0.0024, "workloadb": 0.0011, "workloadc": 0.00092,
                "workloadd": 0.001, "workloade": 0.0045, "workloadf": 0.0031},
}

# DBLP, one execution on the complete data: (seconds, scales with the data).
QUERY_COST = {
    ("mongodb", "point_read", "primary"): (0.0004, False),
    ("mongodb", "author_search", "noindex"): (6.2, True),
    ("mongodb", "author_search", "index"): (0.0005, False),
    ("mongodb", "year_type_filter", "noindex"): (5.5, True),
    ("mongodb", "year_type_filter", "index"): (0.01, False),
    ("mongodb", "per_year", "noindex"): (9.5, True),
    ("mongodb", "per_year", "index"): (10.0, True),
    ("mongodb", "top_venues", "noindex"): (12.4, True),
    ("mongodb", "top_venues", "index"): (12.6, True),
    ("mongodb", "top_authors", "noindex"): (73.3, True),
    ("mongodb", "top_authors", "index"): (73.5, True),
    ("mongodb", "coauthors", "noindex"): (6.7, True),
    ("mongodb", "coauthors", "index"): (0.001, False),
    ("couchdb", "point_read", "primary"): (0.0015, False),
    ("couchdb", "author_search", "noindex"): (270.0, True),
    ("couchdb", "author_search", "view"): (0.005, False),
    ("couchdb", "year_type_filter", "noindex"): (262.0, True),
    ("couchdb", "year_type_filter", "mango"): (0.12, False),
    ("couchdb", "year_type_filter", "view"): (0.1, False),
    ("couchdb", "per_year", "view"): (0.06, False),
    ("couchdb", "top_venues", "view"): (2.4, True),
    ("couchdb", "top_authors", "view"): (113.0, True),
    ("couchdb", "coauthors", "noindex"): (268.0, True),
    ("couchdb", "coauthors", "view"): (0.006, False),
    ("postgres", "point_read", "primary"): (0.0004, False),
    ("postgres", "author_search", "noindex"): (6.2, True),
    ("postgres", "author_search", "index"): (0.0005, False),
    ("postgres", "year_type_filter", "noindex"): (5.5, True),
    ("postgres", "year_type_filter", "index"): (0.01, False),
    ("postgres", "per_year", "noindex"): (9.5, True),
    ("postgres", "per_year", "index"): (10.0, True),
    ("postgres", "top_venues", "noindex"): (12.4, True),
    ("postgres", "top_venues", "index"): (12.6, True),
    ("postgres", "top_authors", "noindex"): (73.3, True),
    ("postgres", "top_authors", "index"): (73.5, True),
    ("postgres", "coauthors", "noindex"): (6.7, True),
    ("postgres", "coauthors", "index"): (0.001, False),
}
BUILD = {  # complete data
    ("mongodb", "author"): 51, ("mongodb", "type_year"): 18, ("mongodb", "year"): 16,
    ("couchdb", "type_year", "mango"): 380, ("couchdb", "author", "view"): 2045,
    ("couchdb", "type_year", "view"): 901, ("couchdb", "year", "view"): 809,
    ("couchdb", "venue", "view"): 808,
    ("postgres", "author"): 51, ("postgres", "type_year"): 18,
    ("postgres", "year"): 16, ("postgres", "venue"): 16,
}
COMPACTION = {  # complete data (CouchDB extrapolated from a sample of 100,000)
    ("mongodb", "noindex"): 60, ("mongodb", "index"): 90,
    ("couchdb", "noindex"): 1060, ("couchdb", "index"): 1840,
    ("postgres", "noindex"): 60, ("postgres", "index"): 90,
}
WRITES = {("mongodb", False): 0.1, ("mongodb", True): 0.3,  # one repetition
          ("couchdb", False): 0.6, ("couchdb", True): 2.2,
          ("postgres", False): 0.1, ("postgres", True): 0.3}
INGEST = {"mongodb": 430, "couchdb": 1400, "postgres": 430}  # complete data
PARAMS_FULL = 120          # computing the parameters on the complete data
PARAMETERS = {"point_read": 100, "author_search": 20, "year_type_filter": 20,
              "per_year": 1, "top_venues": 1, "top_authors": 1, "coauthors": 20}


@dataclass
class Item:
    key: str
    estimate: float


@dataclass
class Task:
    part: str
    label: str
    action: str
    args: dict
    items: list = field(default_factory=list)
    overhead: float = 0

    @property
    def estimate(self):
        return self.overhead + sum(item.estimate for item in self.items)


def dblp_series(database, queries, indexed):
    """[(query, variant)] measured in a state, as bench/dblp_workload.py plans them."""
    target = MongoDB if database == "mongodb" else CouchDB if database == "couchdb" else Postgres
    series = []
    for query in queries:
        if query == "point_read" and indexed:
            continue
        series += [(query, variant) for variant in target.variants(query, indexed)]
    return series


def query_cost(database, query, variant, scale):
    seconds, scales = QUERY_COST.get((database, query, variant), (1.0, True))
    return seconds * scale if scales else seconds


# -- YCSB ---------------------------------------------------------------------


def ycsb_tasks(config):
    settings = config["ycsb"]
    databases = list(config["run"]["databases"])
    caches = ["warm", "cold"] if settings["cache"] == "both" else [settings["cache"]]
    records, operations = settings["records"], settings["operations"]
    tasks = []
    for repetition in range(1, settings["repetitions"] + 1):
        order = databases if repetition % 2 else list(reversed(databases))
        for database in order:
            tasks.append(Task("ycsb", f"YCSB · start {LABELS[database]}", "start",
                              {"database": database}, overhead=START_DATABASE))
            for cache in caches:
                for workload in settings["workloads"]:
                    load = Item(f"{workload}/load", JVM + records * YCSB_INSERT[database])
                    run = Item(f"{workload}/run", JVM + operations * YCSB_OPERATION[database].get(
                        workload, sum(YCSB_OPERATION[database].values()) / len(YCSB_OPERATION[database])))
                    base = f"YCSB · rep {repetition}/{settings['repetitions']} · {LABELS[database]} · {workload}"
                    args = {"database": database, "workload": workload, "repetition": repetition}
                    if cache == "warm":
                        tasks.append(Task("ycsb", base, "ycsb", {**args, "cache": "warm"},
                                          [load, run], overhead=CLIENT))
                    else:
                        tasks.append(Task("ycsb", f"{base} · cold: load", "ycsb_phase",
                                          {**args, "cache": "cold", "phase": "load"}, [load], CLIENT))
                        tasks.append(Task("ycsb", f"{base} · cold: restart", "restart",
                                          {"database": database}, overhead=RESTART))
                        tasks.append(Task("ycsb", f"{base} · cold: run", "ycsb_phase",
                                          {**args, "cache": "cold", "phase": "run"}, [run], CLIENT))
    tasks.append(Task("ycsb", "YCSB · report", "report", {}, overhead=REPORT))
    return tasks


# -- DBLP ---------------------------------------------------------------------


def dblp_step_items(database, step, settings, queries, scale):
    """Items of a DBLP step, with the keys bench/dblp_workload.py reports."""
    items = []
    if step == "prepare":
        if settings["compaction"]:
            items.append(Item("noindex/compaction", COMPACTION[(database, "noindex")] * scale + 1))
        return items, 10
    if step in ("noindex", "index"):
        indexed = step == "index"
        series = dblp_series(database, queries, indexed)
        check = 0.0
        for query, variant in series:
            count = PARAMETERS[query]
            repetitions = settings["repetitions"]
            if variant == "noindex":
                count = min(count, settings["scan_params"])
                repetitions = settings["scan_repetitions"]
            cost = query_cost(database, query, variant, scale)
            check += count * cost
            executions = count * (repetitions + settings["warmup"] - 1)
            items.append(Item(f"{step}/{query}/{variant}", executions * cost + 0.5))
        items.insert(0, Item(f"{step}/check", check + 1))
        if settings["write_repetitions"]:
            items.append(Item(f"{step}/writes",
                              settings["write_repetitions"] * WRITES[(database, indexed)] + 1))
        return items, 5
    if step == "build":
        if database == "mongodb":
            names = {name: index for index, name in mongo_index_names().items()}
            items = [Item(f"build/{name}/{names[name]}", BUILD[(database, name)] * scale + 1)
                     for name in MONGO_INDEXES]
        elif database == "couchdb":
            items = [Item(f"build/{name}/mango", BUILD[(database, name, "mango")] * scale + 3)
                     for name in COUCH_MANGO]
            items += [Item(f"build/{name}/view", BUILD[(database, name, "view")] * scale + 3)
                      for name, _, _ in COUCH_VIEWS.values()]
        else:
            items = [Item(f"build/{logical}/{name}", BUILD[(database, logical)] * scale + 1)
                     for logical, (name, _) in POSTGRES_INDEXES.items()]
        if settings["compaction"]:
            items.append(Item("index/compaction", COMPACTION[(database, "index")] * scale + 1))
        return items, 5
    raise ValueError(step)


def dblp_tasks(config, documents, params_cached):
    settings, databases = config["dblp"], config["run"]["databases"]
    scale = documents / FULL_DOCUMENTS
    queries = settings["queries"] or list(QUERIES)
    sample = settings["sample_size"] if settings["dataset"] == "sample" else None
    tasks = [Task("dblp", "DBLP · data in all databases (loaded if missing)", "load",
                  {"sample": sample}, overhead=LOAD_CHECK),
             Task("dblp", "DBLP · query parameters and expected results", "params", {},
                  overhead=5 if params_cached else PARAMS_FULL * scale + 5)]
    for database in databases:
        name = LABELS[database]
        tasks.append(Task("dblp", f"DBLP · start {name}", "start", {"database": database},
                          overhead=START_DATABASE))
        if settings["ingest"]:
            tasks.append(Task("dblp", f"DBLP · {name} · ingest (load again, timed)", "ingest",
                              {"database": database}, [Item(f"load/{database}", INGEST[database] * scale)]))
        for step in ("prepare", "noindex", "build", "index"):
            if step in settings["steps"]:
                items, overhead = dblp_step_items(database, step, settings, queries, scale)
                tasks.append(Task("dblp", f"DBLP · {name} · {step}", "dblp",
                                  {"database": database, "step": step}, items, CLIENT + overhead))
        if "cold" in settings["steps"]:
            series = [(q, v) for q, v in [("point_read", "primary")] if q in queries]
            series += dblp_series(database, queries, indexed=True)
            for repetition in range(1, settings["cold_repetitions"] + 1):
                for query, variant in series:
                    label = (f"DBLP · {name} · cold {repetition}/{settings['cold_repetitions']} · "
                             f"{query}/{variant}")
                    tasks.append(Task("dblp", f"{label}: restart", "restart", {"database": database},
                                      overhead=RESTART))
                    cost = 2 * query_cost(database, query, variant, scale) * PARAMETERS[query]
                    tasks.append(Task("dblp", label, "cold",
                                      {"database": database, "query": query, "variant": variant,
                                       "repetition": repetition},
                                      [Item(f"cold/{query}/{variant}", cost + 0.5)], CLIENT))
    tasks.append(Task("dblp", "DBLP · report", "report", {}, overhead=REPORT))
    return tasks


def build(config, documents=FULL_DOCUMENTS, params_cached=False):
    """Every task of a run, in order."""
    tasks = []
    if "ycsb" in config["run"]["parts"]:
        tasks += ycsb_tasks(config)
    if "dblp" in config["run"]["parts"]:
        tasks += dblp_tasks(config, documents, params_cached)
    return tasks


def total(tasks, part=None):
    return sum(task.estimate for task in tasks if part in (None, task.part))


def duration(seconds):
    """1 h 05 min, 12 min 30 s, 45 s."""
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours} h {minutes:02d} min"
    if minutes:
        return f"{minutes} min {secs:02d} s"
    return f"{secs} s"

