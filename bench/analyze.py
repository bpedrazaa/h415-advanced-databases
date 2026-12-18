"""The analysis of a run: one report that starts with what to conclude, and
the data exported for deeper analyses.

    uv run bench analyze           lists the runs and asks which one (Enter: the latest)
    uv run bench analyze 1         the latest run (2: the one before...)
    uv run bench analyze NAME      a run by its name, or one of its directories
    uv run bench analyze --open    also opens the report in the browser

A run is what one `uv run bench run` produced: results/<stamp>_ycsb/ and
results/<stamp>_dblp/. Its analysis goes to results/<stamp>_report/:

  report.html     open this one: can the run be used, the measured systems at
                  a glance, the findings, every table and chart, how to read them
  report.md       the same in Markdown (charts in charts/)
  <stamp>.xlsx    every table and every measured value, for Excel,
                  LibreOffice or Google Sheets
  data/           the same as CSV, for pandas or R:
                    measurements.csv  one row per measured value, both parts
                    summary.csv       n, median, p95, min, max, mean, sd per group
                    comparison.csv    the table "at a glance", with numbers
                    conditions.csv    settings, machine and versions

It is written at the end of each part of a run; `analyze` writes it again.

How the comparison "at a glance" is made (the choices are explained in the
report, section "How to read this report"):

  * each database at its best: for a DBLP query, the fastest of the variants
    it was measured with (indexes, Mango, views); the variants without
    secondary indexes are compared separately;
  * the winner is the database with the best median; the ratio is the
    winner's median over the runner-up's;
  * consistency: for a query run with several parameters, the medians of
    each parameter are compared one by one ("20/20 parameters"); otherwise
    the repetitions: "clear" when every measure of the winner beats every
    measure of the other databases.
"""

import base64
import csv
import datetime
import html
import statistics
from collections import defaultdict, namedtuple
from dataclasses import dataclass, field
from pathlib import Path

from bench import report
from bench.output import FIELDS, RESULTS_NAME, read_results
from bench.plan import duration as clock
from dblp import common

RESULTS_DIR = common.ROOT_DIR / "results"
PARTS = {"ycsb": "YCSB", "dblp": "DBLP"}
DATABASES, LABELS = report.DATABASES, report.LABELS
LEVELS = {"yes": "Usable for the report: yes",
          "reservations": "Usable for the report: yes, with reservations",
          "no": "Usable for the report: no"}
SYMBOLS = {"yes": "✓", "reservations": "!", "no": "✗"}
UNITS = {"ops": "ops/s", "ms": "ms", "s": "s", "bytes": "bytes"}
TIE = 1.05  # the top two medians closer than 5%: about equal


# ---------------------------------------------------------------------------
# Runs


@dataclass
class Run:
    """The directories of one run, one per part."""
    name: str
    dirs: dict = field(default_factory=dict)    # part -> results/<stamp>_<part>
    metas: dict = field(default_factory=dict)   # part -> its meta.txt

    @property
    def parts(self):
        return [part for part in PARTS if part in self.dirs]

    def meta(self, key, default=""):
        """A value of meta.txt, from the first part that has it."""
        for part in self.parts:
            if self.metas[part].get(key):
                return self.metas[part][key]
        return default

    @property
    def mode(self):
        return self.meta("mode", "?")

    @property
    def started(self):
        dates = []
        for part in self.parts:
            try:
                dates.append(datetime.datetime.fromisoformat(self.metas[part]["date"]).timestamp())
            except (KeyError, ValueError):
                dates.append((self.dirs[part] / RESULTS_NAME).stat().st_mtime)
        return datetime.datetime.fromtimestamp(min(dates))

    @property
    def output(self):
        return self.dirs[self.parts[0]].parent / f"{self.name}_report"


def run_name(directory):
    """results/<stamp>_dblp -> <stamp>."""
    name = Path(directory).name
    for suffix in ("_report", *(f"_{part}" for part in PARTS)):
        if name.endswith(suffix):
            return name[:-len(suffix)]
    return name


def part_of(directory, meta):
    if meta.get("part") in PARTS:
        return meta["part"]
    with open(directory / RESULTS_NAME, encoding="utf-8") as f:
        rows = csv.DictReader(f)
        first = next(rows, None)
    return first["part"] if first else ""


def run_of(name, directories):
    run = Run(name)
    for directory in directories:
        directory = Path(directory)
        meta = report.read_meta(directory)
        part = part_of(directory, meta)
        if part in PARTS:
            run.dirs[part], run.metas[part] = directory, meta
    return run


def run_directories(results_dir=RESULTS_DIR):
    """The run directories of results/, at the top level and one level down."""
    for entry in sorted(Path(results_dir).iterdir()):
        if not entry.is_dir():
            continue
        if (entry / RESULTS_NAME).is_file():
            yield entry
            continue
        for child in sorted(entry.iterdir()):
            if child.is_dir() and (child / RESULTS_NAME).is_file():
                yield child


def find_runs(results_dir=RESULTS_DIR):
    """The runs of results/, the latest first."""
    groups = defaultdict(list)
    for directory in run_directories(results_dir):
        groups[run_name(directory)].append(directory)
    runs = [run_of(name, directories) for name, directories in groups.items()]
    return sorted((run for run in runs if run.parts), key=lambda run: run.started, reverse=True)


class NotFound(Exception):
    pass


def select(runs, choice):
    """The run a choice designates: its number in the list (1: the latest),
    its name, the beginning of its name, or one of its directories."""
    choice = choice.strip()
    if choice.isdigit():
        if not 1 <= int(choice) <= len(runs):
            raise NotFound(f"no run number {choice}: there are {len(runs)}")
        return runs[int(choice) - 1]
    name = run_name(choice.rstrip("/\\"))
    exact = [run for run in runs if run.name == name]
    if exact:
        return exact[0]
    found = [run for run in runs if run.name.startswith(name)]
    if len(found) == 1:
        return found[0]
    if found:
        raise NotFound(f"{choice!r} matches several runs: {', '.join(r.name for r in found)}")
    raise NotFound(f"no run named {choice!r} in results/")


def quick_status(run):
    """What makes a run unusable, from its meta.txt only (for the list)."""
    if run.mode == "test":
        return "test mode"
    conditions = {run.metas[p].get("measurement_conditions", "") for p in run.parts} - {"ok"}
    if conditions:
        return ", ".join(sorted(c or "conditions not recorded" for c in conditions))
    return "ok"


# ---------------------------------------------------------------------------
# Can the run be used?


@dataclass
class Verdict:
    level: str            # yes, reservations, no
    reasons: list         # why not, or the reservations

    @property
    def headline(self):
        return LEVELS[self.level]


def missing_results(part, meta, rows):
    """What the settings of a part promised and its results do not hold."""
    missing = []
    databases = meta.get("databases", "").split()
    if part == "ycsb":
        repetitions = int(meta.get("repetitions") or 0)
        caches = ["warm", "cold"] if meta.get("cache") == "both" else [meta.get("cache") or "warm"]
        done = defaultdict(set)
        for row in rows:
            if row["phase"] == "run" and row["metric"] == "throughput_ops_s":
                done[(row["database"], row["workload"], row["cache"] or "warm")].add(row["repetition"])
        for db in databases:
            for workload in meta.get("workloads", "").split():
                for cache in caches:
                    reps = len(done[(db, workload, cache)])
                    if reps < repetitions:
                        missing.append(f"{LABELS.get(db, db)} {workload_short(workload)}"
                                       + (f" {cache}" if len(caches) > 1 else "")
                                       + (f" ({reps} of {repetitions} repetitions)" if reps else ""))
        return missing
    steps = meta.get("steps", "").replace(",", " ").split()
    found = defaultdict(set)
    for row in rows:
        if row["phase"] == "query":
            found[row["database"]].add("noindex" if row["variant"] == "noindex" else
                                       "cold" if row["cache"] == "cold" else "index")
        elif row["phase"] == "index_build":
            found[row["database"]].add("build")
    for db in databases:
        lacking = [step for step in steps if step in ("noindex", "build", "index", "cold")
                   and step not in found[db]]
        if lacking:
            missing.append(f"{LABELS.get(db, db)} {', '.join(lacking)}")
    return missing


def check(run, rows):
    """Can the numbers of the run go in a report, and why not."""
    blocking, reservations = [], []
    if run.mode == "test":
        blocking.append("test mode: reduced data and a single repetition. It only checks that "
                        "everything works; its numbers mean nothing")
    states = {part: run.metas[part].get("measurement_conditions", "") for part in run.parts}
    for state in dict.fromkeys(states.values()):
        parts = [PARTS[p] for p, s in states.items() if s == state]
        where = "" if len(parts) == len(states) else f"{', '.join(parts)}: "
        if state and state != "ok":
            blocking.append(f"{where}the machine was not in measurement conditions ({state}): "
                            "plug it in and choose the performance profile")
        elif not state:
            reservations.append(f"{where}the power state was not recorded")
    dirty = [PARTS[p] for p in run.parts if run.metas[p].get("git_dirty") == "yes"]
    if dirty:
        where = "" if len(dirty) == len(run.parts) else f"{', '.join(dirty)}: "
        reservations.append(f"{where}the code had uncommitted changes (git_dirty=yes): the exact "
                            "code measured cannot be found again")
    for part in run.parts:
        meta, label = run.metas[part], PARTS[part]
        missing = missing_results(part, meta, rows[part])
        if missing:
            blocking.append(f"{label}: incomplete (the run stopped?), no results for "
                            + ", ".join(missing[:6]) + (" ..." if len(missing) > 6 else ""))
        if run.mode != "test":
            repetitions = int(meta.get("repetitions") or 0)
            if repetitions < 3:
                reservations.append(f"{label}: {plural(repetitions, 'repetition')}, too few to see "
                                    "how much the numbers vary (3 or more)")
            if part == "dblp" and meta.get("dataset") == "sample":
                reservations.append(f"DBLP: a random sample of {int(meta.get('documents', 0)):,} "
                                    "documents, not the complete data")
        if part == "ycsb":
            failed = sum(row["value"] for row in rows[part] if row["metric"] == "failed")
            if failed:
                reservations.append(f"YCSB: {failed:,.0f} operations failed (table \"Failed "
                                    "operations\"): mention them")
    if run.mode == "?":
        reservations.append("run from before the modes: its settings are partly unknown")
    level = "no" if blocking else "reservations" if reservations else "yes"
    return Verdict(level, blocking + reservations)


# ---------------------------------------------------------------------------
# Comparison


# title: in the tables; lead: start of its finding (none: one sentence per
# comparison); noun: what its comparisons are; brief: title in the terminal
Group = namedtuple("Group", "title lead noun brief")
GROUPS = {
    "ycsb_run": Group("YCSB, run phase: throughput", "YCSB, run phase", "workloads", "YCSB run"),
    "ycsb_load": Group("YCSB, load phase: throughput", "", "", "YCSB load"),
    "dblp_index": Group("DBLP queries with indexes (warm cache)", "DBLP queries with indexes",
                        "queries", "DBLP, indexes"),
    "dblp_noindex": Group("DBLP queries without secondary indexes (full scans)",
                          "DBLP queries without secondary indexes", "queries", "DBLP, no index"),
    "dblp_cold": Group("DBLP queries right after a restart (cold cache)",
                       "DBLP queries right after a restart", "queries", "DBLP, cold cache"),
    "dblp_cost": Group("DBLP: what the indexes cost", "", "", "DBLP, indexes cost"),
    "dblp_writes": Group("DBLP writes: one batch of documents, with the indexes",
                         "DBLP writes with the indexes", "operations", "DBLP, writes"),
}
BETTER = {"ops": "higher", "ms": "faster", "s": "faster", "bytes": "smaller"}


@dataclass
class Comparison:
    group: str
    label: str            # what is compared
    short: str            # its name in a sentence, and in the terminal
    kind: str             # unit of the values: ops, ms, s, bytes
    values: dict          # database -> median
    variants: dict = field(default_factory=dict)   # database -> how it was measured
    winner: str = ""      # "" when about equal or not compared
    runner_up: str = ""   # second best when there is a ranking
    ratio: float = None   # winner median / runner-up median
    consistency: str = ""  # clear, mostly, uncertain, single measurement; "" not assessed
    detail: str = ""      # "20/20 parameters", "3 vs 3 repetitions, ranges apart"

    @property
    def higher_is_better(self):
        return self.kind == "ops"

    @property
    def better(self):
        return BETTER[self.kind]


def compare(group, label, short, kind, measures, variants=None, assess=True):
    """measures: {database: {parameter: [values]}} (one parameter "" when the
    values are repetitions of the same measure)."""
    measures = {db: m for db, m in measures.items() if any(m.values())}
    values = {db: statistics.median([v for vs in m.values() for v in vs]) for db, m in measures.items()}
    c = Comparison(group, label, short, kind, values, variants or {})
    if len(values) < 2:
        return c

    def beats(x, y):
        return x > y if c.higher_is_better else x < y

    ranked = sorted(values, key=lambda db: values[db], reverse=c.higher_is_better)
    c.winner, c.runner_up = ranked[0], ranked[1]
    top, second = values[c.winner], values[c.runner_up]
    c.ratio = max(top, second) / min(top, second) if min(top, second) > 0 else float("inf")
    if c.ratio < TIE:
        c.winner = ""
        return c
    if not assess:
        return c

    common_parameters = sorted(set.intersection(*(set(measures[db]) for db in measures)))
    if len(common_parameters) >= 2:
        per = {db: {p: statistics.median(measures[db][p]) for p in common_parameters}
               for db in measures}
        wins = sum(all(beats(per[c.winner][p], per[other][p])
                       for other in measures if other != c.winner)
                   for p in common_parameters)
        total = len(common_parameters)
        c.detail = f"{wins}/{total} parameters"
        c.consistency = ("clear" if wins == total else "mostly" if wins >= 0.8 * total
                         else "uncertain")
        return c
    won = [v for vs in measures[c.winner].values() for v in vs]
    lost = [v for db, by_parameter in measures.items() if db != c.winner
            for vs in by_parameter.values() for v in vs]
    counts = {db: sum(len(vs) for vs in by_parameter.values())
              for db, by_parameter in measures.items()}
    if all(count == 1 for count in counts.values()):
        c.consistency, c.detail = "single measurement", "1 measurement each"
        return c
    apart = beats(min(won), max(lost)) if c.higher_is_better else beats(max(won), min(lost))
    c.detail = f"{len(won)} vs {len(lost)} measurements, ranges {'apart' if apart else 'overlap'}"
    c.consistency = "clear" if apart else "uncertain"
    return c


def workload_short(workload):
    return f"workload {workload.removeprefix('workload').upper()}"


def ycsb_comparisons(rows, meta):
    data = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row["operation"] == "OVERALL" and row["metric"] == "throughput_ops_s":
            data[(row["phase"], row["workload"], row["cache"] or "warm")][row["database"]].append(
                row["value"])
    caches = sorted({key[2] for key in data}, key=lambda c: c != "warm")
    comparisons = []
    for workload in sorted({key[1] for key in data if key[0] == "run"}):
        for cache in caches:
            values = data[("run", workload, cache)]
            label = (f"{report.workload_label(workload)}: {report.WORKLOADS.get(workload, '')}"
                     + (f" ({cache} cache)" if len(caches) > 1 else ""))
            short = workload_short(workload) + (f" ({cache})" if len(caches) > 1 else "")
            comparisons.append(compare("ycsb_run", label, short, "ops",
                                       {db: {"": values[db]} for db in values}))
    for cache in caches:
        values = defaultdict(list)
        for (phase, _, c), by_db in data.items():
            if phase == "load" and c == cache:
                for db, vs in by_db.items():
                    values[db] += vs
        if values:
            records = int(meta.get("records") or 0)
            label = (f"Insert {records:,} records" + (f", {cache} cache" if len(caches) > 1 else "")
                     + " (every load of the run)")
            short = "load" + (f" ({cache})" if len(caches) > 1 else "")
            comparisons.append(compare("ycsb_load", label, short, "ops",
                                       {db: {"": vs} for db, vs in values.items()}))
    return comparisons


def dblp_comparisons(rows, summary, meta):
    # (cache, query, database, variant) -> parameter -> values
    queries = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row["phase"] == "query" and row["metric"] == "latency_ms":
            queries[(row["cache"] or "warm", row["workload"], row["database"], row["variant"])][
                row["sample"]].append(row["value"])

    def best(cache, query, db, indexed):
        candidates = [(variant, parameters) for (c, q, d, variant), parameters in queries.items()
                      if (c, q, d) == (cache, query, db) and (variant != "noindex") == indexed]
        if not candidates:
            return None
        return min(candidates, key=lambda item: statistics.median(
            [v for vs in item[1].values() for v in vs]))

    comparisons = []
    for group, cache, indexed in (("dblp_index", "warm", True), ("dblp_noindex", "warm", False),
                                  ("dblp_cold", "cold", True)):
        for query in report.QUERIES:
            chosen = {db: best(cache, query, db, indexed) for db in DATABASES}
            chosen = {db: found for db, found in chosen.items() if found}
            if len(chosen) < 2:
                continue  # a comparison needs at least two databases
            comparisons.append(compare(
                group, f"{query}: {report.QUERY_LABELS[query]}", query, "ms",
                {db: parameters for db, (_, parameters) in chosen.items()},
                {db: variant for db, (variant, _) in chosen.items()}))

    builds = defaultdict(list)
    for key, s in report.lookup(summary, phase="index_build", metric="duration_s").items():
        builds[key[0]].append(s["median"])
    if builds:
        comparisons.append(compare(
            "dblp_cost", "Build every secondary index (one after the other)", "index builds",
            "s", {db: {"": [sum(vs)]} for db, vs in builds.items()},
            {db: f"{len(vs)} indexes" for db, vs in builds.items()}, assess=False))
    for state, label in (("noindex", "Disk after compaction: the data"),
                         ("index", "Disk after compaction: data + indexes")):
        sizes = defaultdict(float)
        for key, s in report.lookup(summary, phase="disk", variant=state, metric="file_bytes").items():
            sizes[key[0]] += s["median"]
        if sizes:
            short = "disk: " + ("data" if state == "noindex" else "data + indexes")
            comparisons.append(compare("dblp_cost", label, short, "bytes",
                                       {db: {"": [v]} for db, v in sizes.items()}, assess=False))
    batch = int(meta.get("write_batch") or 0)
    for operation in ("insert", "update", "delete"):
        totals = defaultdict(lambda: defaultdict(float))  # db -> repetition -> ms
        refreshed = set()
        for row in rows:
            if (row["workload"] == "writes" and row["variant"] == "index"
                    and row["operation"] == operation and row["metric"] == "latency_ms"
                    and row["phase"] in ("write", "index_refresh")):
                totals[row["database"]][row["repetition"]] += row["value"]
                if row["phase"] == "index_refresh":
                    refreshed.add(row["database"])
        if totals:
            comparisons.append(compare(
                "dblp_writes", f"{operation.capitalize()} {batch:,} documents", operation, "ms",
                {db: {"": list(reps.values())} for db, reps in totals.items()},
                {db: "write + view refresh" for db in refreshed}))
    return comparisons


def ratio_text(ratio):
    return f"{ratio:,.1f}×" if ratio < 10 else f"{ratio:,.0f}×"


def value_text(value, kind):
    if value is None:
        return "–"
    if kind == "ops":
        return f"{value:,.0f} ops/s"
    if kind == "ms":
        return report.duration(value)
    if kind == "bytes":
        return report.size(value)
    return f"{value:,.1f} s" if value < 60 else clock(value)


def result_text(c):
    if c.ratio is None:
        return "–"
    if not c.winner:
        return f"top two about equal ({c.ratio:.2f}×)"
    return f"{LABELS[c.winner]}, {ratio_text(c.ratio)} {c.better}"


def consistency_text(c):
    if not c.consistency:
        return "–"
    return c.consistency + (f" ({c.detail})" if c.detail and c.consistency != "single measurement" else "")


def findings(comparisons):
    """A sentence per group of comparisons: who wins, how often, by how much."""
    lines = []
    for group, (_, lead, noun, _) in GROUPS.items():
        items = [c for c in comparisons if c.group == group and c.ratio is not None]
        if not items:
            continue
        if not noun:  # costs: one sentence each
            for c in items:
                values = ", ".join(f"{LABELS[db]} {value_text(c.values[db], c.kind)}"
                                   for db in DATABASES if db in c.values)
                lines.append(f"{c.label}: {values} ({result_text(c)}).")
            continue
        parts = []
        for db in DATABASES:
            won = sorted((c for c in items if c.winner == db), key=lambda c: c.ratio)
            if not won:
                continue
            if len(won) == len(items) and len(items) > 1:
                names = f"both {noun}" if len(items) == 2 else f"all {len(items)} {noun}"
            elif len(won) <= 3:
                names = ", ".join(c.short for c in won)
            else:
                names = f"{len(won)} of {len(items)} {noun}"
            span = (ratio_text(won[0].ratio) if len(won) == 1
                    else f"{ratio_text(won[0].ratio)} to {ratio_text(won[-1].ratio)}")
            verb = "has the higher throughput" if won[0].higher_is_better else "is faster"
            parts.append(f"{LABELS[db]} {verb} on {names} ({span})")
        equal = [c.short for c in items if not c.winner]
        if equal:
            parts.append(f"top two about equal on {', '.join(equal)}")
        lines.append(f"{lead}: " + "; ".join(parts) + ".")
    doubtful = [c for c in comparisons if c.consistency in ("uncertain", "single measurement")]
    if doubtful:
        lines.append(f"{len(doubtful)} of {len(comparisons)} comparisons are uncertain or rest on a "
                     "single measurement (column Consistency): do not conclude from them alone.")
    return lines


# ---------------------------------------------------------------------------
# The analysis


@dataclass
class Analysis:
    run: Run
    rows: dict             # part -> rows of results.csv
    summaries: dict        # part -> statistics
    verdict: Verdict
    comparisons: list
    findings: list
    tables: dict           # part -> [report.Table]
    charts: dict           # part -> [png]
    output: Path

    @property
    def html(self):
        return self.output / "report.html"

    @property
    def databases(self):
        """Databases with at least one measured value in the run."""
        measured = {row["database"] for rows in self.rows.values() for row in rows}
        return [db for db in DATABASES if db in measured]

    @property
    def xlsx(self):
        return self.output / f"{self.run.name}.xlsx"


def analyse(run, charts=True):
    rows = {part: read_results(run.dirs[part] / RESULTS_NAME) for part in run.parts}
    summaries = {part: report.summarize(rows[part]) for part in run.parts}
    comparisons = []
    if "ycsb" in rows:
        comparisons += ycsb_comparisons(rows["ycsb"], run.metas["ycsb"])
    if "dblp" in rows:
        comparisons += dblp_comparisons(rows["dblp"], summaries["dblp"], run.metas["dblp"])
    tables = {part: (report.ycsb_tables if part == "ycsb" else report.dblp_tables)(summaries[part])
              for part in run.parts}
    output = run.output
    images = {part: report.charts(part, output / "charts", summaries[part]) if charts else []
              for part in run.parts}
    return Analysis(run, rows, summaries, check(run, rows), comparisons, findings(comparisons),
                    tables, images, output)


def write(run, charts=True):
    """Analyses a run and writes its report and its exports; the Analysis."""
    analysis = analyse(run, charts)
    analysis.output.mkdir(parents=True, exist_ok=True)
    (analysis.output / "report.md").write_text(markdown(analysis), encoding="utf-8")
    analysis.html.write_text(to_html(analysis), encoding="utf-8")
    export_csv(analysis)
    export_xlsx(analysis)
    return analysis


# ---------------------------------------------------------------------------
# Texts shared by the formats


def database_names(analysis):
    labels = [LABELS[db] for db in analysis.databases]
    if not labels:
        return "No measured database"
    if len(labels) == 1:
        return labels[0]
    return ", ".join(labels[:-1]) + " and " + labels[-1]


def run_title(analysis):
    return f"{database_names(analysis)}: run {analysis.run.name}"


def glance_title(analysis):
    return f"{database_names(analysis)} at a glance"


def subtitle(analysis):
    run = analysis.run
    parts = " + ".join(PARTS[p] for p in run.parts)
    data = []
    if "ycsb" in run.parts:
        m = run.metas["ycsb"]
        data.append(f"YCSB {int(m.get('records') or 0):,} records, {int(m.get('operations') or 0):,} "
                    f"operations, {plural(m.get('repetitions', '?'), 'repetition')}")
    if "dblp" in run.parts:
        m = run.metas["dblp"]
        data.append(f"DBLP {int(m.get('documents') or 0):,} documents, "
                    f"{plural(m.get('repetitions', '?'), 'repetition')}")
    mode = "mode not recorded" if run.mode == "?" else f"{run.mode} mode"
    return (f"{mode} · started {run.started:%Y-%m-%d %H:%M} · {parts} · "
            + " · ".join(data))


def plural(count, noun):
    return f"{count} {noun}" + ("" if str(count) == "1" else "s")


def glance_header(databases):
    return ["Compared", *[LABELS[db] for db in databases], "Better", "Consistency"]


def glance_rows(c, databases):
    def cell(db):
        if db not in c.values:
            return "–"
        variant = c.variants.get(db)
        return value_text(c.values[db], c.kind) + (f" ({variant})" if variant else "")
    return [c.label, *[cell(db) for db in databases], result_text(c), consistency_text(c)]


HOW_TO_READ = [
    ("Median", "the middle value of the measurements: half are below, half above. The value "
               "to compare: one slow measurement does not move it, unlike the mean."),
    ("p95", "95% of the measurements are below it: the slow case."),
    ("[min – max]", "the spread of the repetitions."),
    ("Better", "the database with the best median (higher throughput, shorter time, smaller "
               "size) and its margin over the runner-up: their larger median divided by the "
               "smaller one. Below 5% the top two are reported as about equal."),
    ("Consistency", "whether the better database is better measurement by measurement, not only "
                    "on the median. A DBLP query run with many parameters (20 authors, 100 "
                    "keys...) is compared parameter by parameter, each by its median over the "
                    "repetitions: \"20/20 parameters\" means the same database won for each. "
                    "Otherwise (YCSB, aggregations) the repetitions are compared: \"ranges "
                    "apart\" means every measurement of the winner beats every measurement of "
                    "the others. clear: always the same winner; mostly: at least 80% of the "
                    "parameters; uncertain: less, or overlapping ranges: no conclusion; single "
                    "measurement: nothing to compare, more repetitions are needed."),
    ("With indexes", "each database at its best: for a DBLP query, the fastest of the variants "
                     "it was measured with (in brackets), among: index (MongoDB and PostgreSQL "
                     "secondary indexes), mango (CouchDB Mango query with a JSON index), view "
                     "(CouchDB MapReduce view), primary (the _id index of MongoDB and CouchDB, "
                     "and the primary key of PostgreSQL). The time to build those indexes and "
                     "their size are in \"what the indexes cost\": put them next to the query times."),
    ("Without secondary indexes", "noindex: the databases read every document. It shows what "
                                  "an index brings more than it compares the databases."),
    ("Cold cache", "right after a restart of the database: its own caches are empty; the "
                   "operating system may still hold the files in memory unless drop_caches is "
                   "set."),
    ("Writes", "MongoDB and PostgreSQL maintain their indexes during the write; CouchDB updates "
               "its views when they are next read: for CouchDB, the time of the write and of the "
               "view refresh are added."),
    ("YCSB", "one client thread: the throughput is about the inverse of the latency of one "
             "operation. Each workload starts from a freshly loaded database."),
]
RULES = [
    "Compare only numbers of the same run: same machine, same settings.",
    "A difference smaller than the spread between repetitions (consistency uncertain) is not "
    "a difference.",
    "Put each query time next to the cost of its index (build time, disk, writes).",
    "Say what was not measured: one client thread, one machine, one node.",
]


def files_list(analysis):
    name = analysis.run.name
    return [
        ("report.html", "this report"),
        ("report.md", "the same in Markdown, charts in charts/"),
        (f"{name}.xlsx", "for Excel, LibreOffice or Google Sheets: the table at a glance, the "
                         "statistics of every group, every measured value, the conditions"),
        ("data/measurements.csv", "every measured value, one per row, both parts: for pandas or R"),
        ("data/summary.csv", "n, median, p95, min, max, mean, sd of every group of measurements"),
        ("data/comparison.csv", "the table at a glance, with numbers"),
        ("data/conditions.csv", "settings, machine and versions of the run (meta.txt)"),
    ]


COLUMNS_TEXT = ("Columns of measurements.csv: run_name and mode (of the whole run), then run "
                "(directory of the part), part (ycsb, dblp), database, workload (YCSB workload, "
                "or DBLP query, index, \"writes\"), variant (DBLP: primary, noindex, index, mango, "
                "view), phase (YCSB: load, run; DBLP: query, index_build, write, index_refresh, "
                "compaction, disk, ingest), operation, cache (warm, cold), repetition, sample "
                "(DBLP: the parameter), metric, value, unit.")


def pandas_example(analysis):
    folder = analysis.output.relative_to(common.ROOT_DIR).as_posix() \
        if common.ROOT_DIR in analysis.output.parents else analysis.output.as_posix()
    return f"""uv run --with pandas python -c "
import pandas as pd
df = pd.read_csv('{folder}/data/measurements.csv')
q = df[(df.phase == 'query') & (df.metric == 'latency_ms') & (df.cache == 'warm')]
print(q.groupby(['workload', 'database', 'variant'])['value'].median().unstack('database'))
\""""


def conditions(analysis):
    """[(key, value per part)] of the meta.txt of the parts."""
    run = analysis.run
    keys = []
    for part in run.parts:
        keys += [k for k in run.metas[part] if k not in keys]
    return [(key, [run.metas[part].get(key, "") for part in run.parts]) for key in keys]


# ---------------------------------------------------------------------------
# Markdown


def markdown(analysis):
    run, verdict = analysis.run, analysis.verdict
    out = [f"# {run_title(analysis)}", "", subtitle(analysis), "",
           f"## {SYMBOLS[verdict.level]} {verdict.headline}", ""]
    out += [f"* {reason}" for reason in verdict.reasons] or ["Measured in the conditions of a benchmark."]
    out += ["", "## At a glance", ""]
    for group, (title, *_) in GROUPS.items():
        items = [c for c in analysis.comparisons if c.group == group]
        if items:
            out += [f"**{title}**", "",
                    report.table(glance_header(analysis.databases),
                                 [glance_rows(c, analysis.databases) for c in items]), ""]
    out += ["## Findings", ""] + [f"* {line}" for line in analysis.findings] + [""]
    for part in run.parts:
        out += [f"## {PARTS[part]} in detail", ""]
        for t in analysis.tables[part]:
            out += [f"### {t.title}", ""] + ([t.note, ""] if t.note else [])
            out += [report.table(t.header, t.rows), ""]
        for image in analysis.charts[part]:
            out += [f"![{image.stem}](charts/{image.name})", ""]
    out += ["## Conditions of the run", "",
            report.table(["Key"] + [PARTS[p] for p in run.parts],
                         [[key] + values for key, values in conditions(analysis)]), ""]
    out += ["## How to read this report", ""]
    out += [f"* **{term}**: {text}" for term, text in HOW_TO_READ] + ["", "Rules:", ""]
    out += [f"{i}. {rule}" for i, rule in enumerate(RULES, 1)] + [""]
    out += ["## Files and deeper analyses", ""]
    out += [f"* `{name}`: {text}" for name, text in files_list(analysis)]
    out += ["", COLUMNS_TEXT, "", "With pandas, without installing it in the project:", "",
            "```bash", pandas_example(analysis), "```", ""]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# HTML (one file, charts included)


CSS = """
:root { color-scheme: light dark;
  --bg: #f7f6f3; --surface: #ffffff; --ink: #0b0b0b; --ink2: #52514e; --muted: #77756f;
  --rule: #e1e0d9; --mongodb: #2a78d6; --couchdb: #eb6834; --postgres: #2f9e44;
  --good: #1b6e35; --good-bg: #e7f4ea; --warn: #8a5a00; --warn-bg: #fbf1dc;
  --bad: #b42318; --bad-bg: #fdeceb; --code: #f0efea; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #121211; --surface: #1b1b1a; --ink: #f2f1ec; --ink2: #c3c2b7; --muted: #9a9890;
  --rule: #33322e; --good: #6fcf8a; --good-bg: #15271b; --warn: #e8b84a; --warn-bg: #2b2310;
  --bad: #f38b82; --bad-bg: #321a18; --code: #262624; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
  font: 15px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main { max-width: 1120px; margin: 0 auto; padding: 28px 16px 64px; }
h1 { font-size: 1.6rem; margin: 0 0 4px; }
h2 { font-size: 1.25rem; margin: 40px 0 12px; padding-top: 8px; border-top: 1px solid var(--rule); }
h3 { font-size: 1.02rem; margin: 26px 0 6px; }
.sub, .note { color: var(--ink2); }
.note { margin: 0 0 8px; font-size: .92rem; }
nav { margin: 16px 0 0; display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: .92rem; }
a { color: var(--mongodb); }
.verdict { margin: 22px 0 0; padding: 14px 18px; border-radius: 10px; border-left: 5px solid; }
.verdict.yes { background: var(--good-bg); border-color: var(--good); }
.verdict.reservations { background: var(--warn-bg); border-color: var(--warn); }
.verdict.no { background: var(--bad-bg); border-color: var(--bad); }
.verdict strong { font-size: 1.1rem; }
.verdict.yes strong { color: var(--good); } .verdict.reservations strong { color: var(--warn); }
.verdict.no strong { color: var(--bad); }
.verdict ul { margin: 8px 0 0; padding-left: 20px; }
.card { background: var(--surface); border: 1px solid var(--rule); border-radius: 10px;
  padding: 4px 0; overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; font-size: .9rem; }
th, td { padding: 7px 12px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--rule); }
thead th { color: var(--ink2); font-weight: 600; white-space: nowrap; }
tbody tr:last-child td { border-bottom: 0; }
td.num, .nowrap { text-align: right; white-space: nowrap; }
.nowrap { text-align: left; }
tr.group th { background: var(--bg); color: var(--ink); font-weight: 600; padding-top: 12px; }
.dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px;
  vertical-align: 1px; }
.dot.mongodb { background: var(--mongodb); } .dot.couchdb { background: var(--couchdb); }
.dot.postgres { background: var(--postgres); }
.c-clear { color: var(--good); } .c-uncertain { color: var(--bad); }
.c-mostly, .c-single { color: var(--warn); }
ul.findings li { margin: 6px 0; }
figure { margin: 18px 0; background: #fcfcfb; border: 1px solid var(--rule); border-radius: 10px;
  padding: 8px; }
figure img { display: block; max-width: 100%; height: auto; margin: 0 auto; }
dl dt { font-weight: 600; margin-top: 10px; } dl dd { margin: 2px 0 0 0; color: var(--ink2); }
code, pre { font-family: ui-monospace, "SF Mono", Consolas, monospace; font-size: .86rem; }
code { background: var(--code); padding: 1px 5px; border-radius: 4px; }
pre { background: var(--code); padding: 12px 14px; border-radius: 8px; overflow-x: auto; }
details summary { cursor: pointer; color: var(--mongodb); margin: 8px 0; }
.card.fit { width: fit-content; max-width: 100%; }
.card.wrap td { overflow-wrap: anywhere; }
"""


def e(text):
    return html.escape(str(text))


def html_table(header, rows, numeric=None, group_rows=None, css="card"):
    """A table; numeric columns right-aligned. group_rows: {index: title}
    inserts a group heading before that row."""
    numeric = numeric if numeric is not None else [
        bool(rows) and all(report.numeric(row[i]) for row in rows) for i in range(len(header))]
    out = [f'<div class="{css}"><table><thead><tr>']
    out += [f'<th{" class=num" if numeric[i] else ""}>{e(h)}</th>' for i, h in enumerate(header)]
    out.append("</tr></thead><tbody>")
    for index, row in enumerate(rows):
        if group_rows and index in group_rows:
            out.append(f'<tr class="group"><th colspan="{len(header)}">{e(group_rows[index])}</th></tr>')
        out.append("<tr>" + "".join(f'<td{" class=num" if numeric[i] else ""}>{cell}</td>'
                                    for i, cell in enumerate(row)) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def to_html(analysis):
    run, verdict = analysis.run, analysis.verdict
    body = [f"<h1>{e(run_title(analysis))}</h1>",
            f'<p class="sub">{e(subtitle(analysis))}</p>']
    sections = [("verdict", "Usable?"), ("glance", "At a glance"), ("findings", "Findings")]
    sections += [(f"detail-{p}", f"{PARTS[p]} in detail") for p in run.parts]
    sections += [("conditions", "Conditions"), ("how", "How to read"), ("files", "Files and export")]
    body.append("<nav>" + "".join(f'<a href="#{i}">{e(t)}</a>' for i, t in sections) + "</nav>")

    reasons = "".join(f"<li>{e(r)}</li>" for r in verdict.reasons) or \
        "<li>Measured in the conditions of a benchmark.</li>"
    body.append(f'<section id="verdict" class="verdict {verdict.level}"><strong>'
                f'{SYMBOLS[verdict.level]} {e(verdict.headline)}</strong><ul>{reasons}</ul></section>')

    body.append(f'<h2 id="glance">{e(glance_title(analysis))}</h2>')
    body.append('<p class="note">Medians. In brackets: how each database answered. '
                'Consistency: is the better one better measurement by measurement '
                '(<a href="#how">how to read</a>).</p>')
    rows, groups = [], {}
    for group, (title, *_) in GROUPS.items():
        items = [c for c in analysis.comparisons if c.group == group]
        if items:
            groups[len(rows)] = title
            for c in items:
                cells = [e(x) for x in glance_rows(c, analysis.databases)]
                dot = f'<span class="dot {c.winner}"></span>' if c.winner else ""
                better_index = len(analysis.databases) + 1
                consistency_index = better_index + 1
                cells[better_index] = f'<span class="nowrap">{dot}{cells[better_index]}</span>'
                css = {"clear": "c-clear", "mostly": "c-mostly", "uncertain": "c-uncertain",
                       "single measurement": "c-single"}.get(c.consistency, "")
                cells[consistency_index] = (f'<span class="{css}">{cells[consistency_index]}</span>'
                                            if css else cells[consistency_index])
                rows.append(cells)
    numeric = [False] + [True] * len(analysis.databases) + [False, False]
    body.append(html_table(glance_header(analysis.databases), rows, numeric, groups)
                if rows else "<p>No comparison: a single database was measured.</p>")

    body.append('<h2 id="findings">Findings</h2><ul class="findings">'
                + "".join(f"<li>{e(line)}</li>" for line in analysis.findings) + "</ul>")

    for part in run.parts:
        body.append(f'<h2 id="detail-{part}">{PARTS[part]} in detail</h2>')
        for t in analysis.tables[part]:
            body.append(f"<h3>{e(t.title)}</h3>" + (f'<p class="note">{e(t.note)}</p>' if t.note else ""))
            body.append(html_table(t.header, [[e(c) for c in row] for row in t.rows],
                                   [bool(t.rows) and all(report.numeric(r[i]) for r in t.rows)
                                    for i in range(len(t.header))], css="card fit"))
        for image in analysis.charts[part]:
            data = base64.b64encode(image.read_bytes()).decode("ascii")
            body.append(f'<figure><img alt="{e(image.stem.replace("_", " "))}" '
                        f'src="data:image/png;base64,{data}"></figure>')

    keys = conditions(analysis)
    body.append('<h2 id="conditions">Conditions of the run</h2>'
                '<p class="note">The meta.txt of each part: settings, machine, power state, '
                'versions, resources of the containers. The verdict at the top sums them up.</p>'
                f"<details><summary>Show the {len(keys)} values</summary>")
    body.append(html_table(["Key"] + [PARTS[p] for p in run.parts],
                           [[f"<code>{e(k)}</code>"] + [e(v) for v in values] for k, values in keys],
                           [False] * (len(run.parts) + 1), css="card wrap") + "</details>")

    body.append('<h2 id="how">How to read this report</h2><dl>'
                + "".join(f"<dt>{e(term)}</dt><dd>{e(text)}</dd>" for term, text in HOW_TO_READ)
                + "</dl><h3>Rules</h3><ol>" + "".join(f"<li>{e(r)}</li>" for r in RULES) + "</ol>")

    body.append('<h2 id="files">Files and deeper analyses</h2>'
                f'<p class="note">In <code>{e(analysis.output.name)}/</code>, next to this report:</p><ul>'
                + "".join(f"<li><code>{e(n)}</code>: {e(t)}</li>" for n, t in files_list(analysis))
                + f"</ul><p class=\"note\">{e(COLUMNS_TEXT)}</p>"
                "<p>With pandas, without installing it in the project:</p>"
                f"<pre>{e(pandas_example(analysis))}</pre>")

    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>Benchmark report {e(run.name)}</title><style>{CSS}</style></head>"
            f"<body><main>{''.join(body)}</main></body></html>\n")


# ---------------------------------------------------------------------------
# Export: CSV and Excel


def comparison_records(analysis):
    header = ["group", "compared", "unit", "better_is"]
    for db in analysis.databases:
        header += [db, f"{db}_variant"]
    header += ["winner", "runner_up", "ratio", "consistency", "consistency_detail"]
    rows = []
    for c in analysis.comparisons:
        row = [GROUPS[c.group][0], c.label, UNITS[c.kind],
               "higher" if c.higher_is_better else "lower"]
        for db in analysis.databases:
            row += [c.values.get(db), c.variants.get(db, "")]
        row += [c.winner or ("equal" if c.ratio else ""), c.runner_up,
                round(c.ratio, 3) if c.ratio else None, c.consistency, c.detail]
        rows.append(row)
    return header, rows


def summary_records(analysis):
    header = ["part", *report.KEYS, *report.STATS]
    rows = [[part, *key, *(stats[s] for s in report.STATS)]
            for part in analysis.run.parts for key, stats in analysis.summaries[part].items()]
    return header, rows


def measurement_records(analysis):
    header = ["run_name", "mode", *FIELDS]
    rows = [[analysis.run.name, analysis.run.mode, *(row[f] for f in FIELDS)]
            for part in analysis.run.parts for row in analysis.rows[part]]
    return header, rows


def condition_records(analysis):
    return ["key", *analysis.run.parts], [[k, *values] for k, values in conditions(analysis)]


def export_csv(analysis):
    folder = analysis.output / "data"
    folder.mkdir(parents=True, exist_ok=True)
    for name, records in (("measurements", measurement_records), ("summary", summary_records),
                          ("comparison", comparison_records), ("conditions", condition_records)):
        header, rows = records(analysis)
        with open(folder / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(["" if v is None else v for v in row] for row in rows)


def export_xlsx(analysis):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    book = Workbook()
    readme = book.active
    readme.title = "Read me"
    lines = [(run_title(analysis), True),
             (subtitle(analysis), False), ("", False), (analysis.verdict.headline, True)]
    lines += [(f"  - {r}", False) for r in analysis.verdict.reasons]
    lines += [("", False), ("Findings", True)] + [(f"  - {f}", False) for f in analysis.findings]
    lines += [("", False), ("Sheets", True),
              ("  At a glance: the measured systems, one row per comparison (medians; ratio = "
               "best / runner-up)", False),
              ("  Statistics: n, median, p95, min, max, mean, sd of every group of measurements "
               "(filter the columns, or make a pivot table)", False),
              ("  Measurements: every measured value, one per row", False),
              ("  Conditions: settings, machine and versions of the run", False),
              ("", False), (COLUMNS_TEXT, False), ("", False),
              ("The definitions (median, p95, consistency, variants...) are in report.html, "
               "section \"How to read this report\".", False)]
    for text, bold in lines:
        readme.append([text])
        if bold:
            readme.cell(readme.max_row, 1).font = Font(bold=True)
    readme.column_dimensions["A"].width = 120

    for title, records in (("At a glance", comparison_records), ("Statistics", summary_records),
                           ("Measurements", measurement_records), ("Conditions", condition_records)):
        sheet = book.create_sheet(title)
        header, rows = records(analysis)
        sheet.append(header)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for row in rows:
            sheet.append([number(v) for v in row])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for i, name in enumerate(header, 1):
            sample = [len(str(r[i - 1] if r[i - 1] is not None else "")) for r in rows[:200]]
            sheet.column_dimensions[get_column_letter(i)].width = min(
                60, max([len(name) + 2] + [w + 2 for w in sample]))
    book.save(analysis.xlsx)


def number(value):
    """Numbers stay numbers in the spreadsheet (repetition, sample: integers)."""
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return value


# ---------------------------------------------------------------------------
# Terminal


def show(analysis, console):
    """The essentials of an analysis in the terminal, and where the rest is."""
    from rich.table import Table
    verdict = analysis.verdict
    color = {"yes": "green", "reservations": "yellow", "no": "red"}[verdict.level]
    console.print()
    console.print(f"[bold]{run_title(analysis)}[/bold]")
    console.print(subtitle(analysis), style="dim")
    console.print()
    console.print(f"[bold {color}]{SYMBOLS[verdict.level]} {verdict.headline}[/bold {color}]")
    for reason in verdict.reasons:
        console.print(f"  - {reason}")
    if analysis.comparisons:
        table = Table(title="At a glance (medians)", title_justify="left", title_style="bold",
                      show_edge=False, pad_edge=False)
        for name in glance_header(analysis.databases):
            table.add_column(name, justify="right" if name in LABELS.values() else "left",
                             no_wrap=name != "Compared")
        for group, (*_, brief) in GROUPS.items():
            items = [c for c in analysis.comparisons if c.group == group]
            if not items:
                continue
            table.add_row(f"[bold]{brief}[/bold]")
            for i, c in enumerate(items):
                cells = glance_rows(c, analysis.databases)
                values = [v.replace("write + view refresh", "+ refresh")
                          for v in cells[1:1 + len(analysis.databases)]]
                better, consistency = cells[-2], cells[-1]
                consistency = c.consistency.replace("single measurement", "1 measurement")
                if c.detail and c.consistency not in ("", "single measurement"):
                    consistency += f" ({c.detail.split(' parameters')[0].split(', ranges ')[-1]})"
                if c.winner:
                    better = f"{LABELS[c.winner]} {ratio_text(c.ratio)}"
                table.add_row(f"  {c.short}", *values, better, consistency or "–",
                              end_section=i == len(items) - 1)
        console.print()
        console.print(table)
    if analysis.findings:
        console.print()
        console.print("[bold]Findings[/bold]")
        for line in analysis.findings:
            console.print(f"  - {line}")
    console.print()
    folder = analysis.output
    shown = folder.relative_to(common.ROOT_DIR) if common.ROOT_DIR in folder.parents else folder
    console.print(f"[bold]Full report[/bold]  {shown / 'report.html'}  "
                  "(open it in a browser, or: uv run bench analyze --open)")
    console.print(f"[bold]Excel[/bold]        {shown / analysis.xlsx.name}")
    console.print(f"[bold]CSV[/bold]          {shown / 'data'}/  (measurements.csv: every value, "
                  "for pandas or R)")


def list_runs(runs, console, limit=15):
    from rich.table import Table
    table = Table(title="Runs in results/ (latest first)", title_justify="left",
                  title_style="bold", show_edge=False, pad_edge=False)
    for name in ("#", "Run", "Mode", "Parts", "Started", "Measured in"):
        table.add_column(name, justify="right" if name == "#" else "left")
    for i, run in enumerate(runs[:limit], 1):
        status = quick_status(run)
        table.add_row(str(i), run.name, run.mode, " + ".join(PARTS[p] for p in run.parts),
                      f"{run.started:%Y-%m-%d %H:%M}",
                      f"[green]{status}[/green]" if status == "ok" else f"[yellow]{status}[/yellow]")
    console.print(table)
    if len(runs) > limit:
        console.print(f"... and {len(runs) - limit} older (give their name)", style="dim")


def choose(runs, console):
    """Asks which run to analyse; Enter: the latest."""
    list_runs(runs, console)
    while True:
        answer = console.input("Run to analyse (number or name, Enter: 1): ").strip()
        try:
            return select(runs, answer or "1")
        except NotFound as error:
            console.print(f"[red]{error}[/red]")
