"""Statistics, tables and charts of the runs (used by bench/analyze.py,
`uv run bench analyze`, which assembles them into the report of a run).

  summarize   for every (database, workload, variant, phase, operation,
              cache, metric): n, median, p95, min, max, mean, sd of its values
              (YCSB: over the repetitions; DBLP queries: over every execution,
              all parameters and repetitions)
  *_tables    the tables of each part, as text ready to show
  charts      the charts of each part (MongoDB blue, CouchDB orange in all)
"""

import math
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

KEYS = ("database", "workload", "variant", "phase", "operation", "cache", "metric", "unit")
STATS = ("n", "median", "p95", "min", "max", "mean", "sd")
DATABASES = ("mongodb", "couchdb")
LABELS = {"mongodb": "MongoDB", "couchdb": "CouchDB"}
QUERIES = ("point_read", "author_search", "year_type_filter", "per_year",
           "top_venues", "top_authors", "coauthors")
VARIANTS = ("primary", "noindex", "index", "mango", "view")

# Validated categorical pair (dataviz reference palette, slots 1-2; CVD ΔE 24.7).
COLORS = {"mongodb": "#2a78d6", "couchdb": "#eb6834"}
SURFACE, INK, INK_2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"

WORKLOADS = {
    "workloada": "50% reads, 50% updates",
    "workloadb": "95% reads, 5% updates",
    "workloadc": "100% reads",
    "workloadd": "95% reads of the latest records, 5% inserts",
    "workloade": "95% short scans, 5% inserts",
    "workloadf": "50% reads, 50% read-modify-writes",
}
QUERY_LABELS = {
    "point_read": "the document with a given key",
    "author_search": "the publications of an author",
    "year_type_filter": "the publications of a type between two years",
    "per_year": "number of publications per year",
    "top_venues": "the 20 venues with most publications",
    "top_authors": "the 20 authors with most publications",
    "coauthors": "the co-authors of an author",
}
VARIANT_LABELS = {
    "primary": "by the primary key (_id), both databases",
    "noindex": "no secondary index: every document is read",
    "index": "MongoDB, with its secondary indexes (B-trees)",
    "mango": "CouchDB, Mango query with a JSON index",
    "view": "CouchDB, MapReduce view",
}


@dataclass
class Table:
    """A table of a report, its cells as text ready to show."""
    title: str
    header: list
    rows: list
    note: str = ""


def workload_label(workload):
    """workloada -> Workload A."""
    return f"Workload {workload.removeprefix('workload').upper()}"


# ---------------------------------------------------------------------------
# Statistics


def percentile(values, q):
    """Linear interpolation between closest ranks (q in [0, 100])."""
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q / 100
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def describe(values):
    return {
        "n": len(values),
        "median": statistics.median(values),
        "p95": percentile(values, 95),
        "min": min(values),
        "max": max(values),
        "mean": statistics.mean(values),
        "sd": statistics.stdev(values) if len(values) > 1 else 0.0,
    }


def summarize(rows):
    """{key: stats} over the values of each group of rows."""
    groups = defaultdict(list)
    for row in rows:
        if not row["cache"] and (row["phase"] in ("query", "load", "run")):
            row = {**row, "cache": "warm"}  # runs from before the cache column: all warm
        groups[tuple(row[k] for k in KEYS)].append(row["value"])
    return {key: describe(values) for key, values in sorted(groups.items())}


def lookup(summary, **wanted):
    """Stats of the groups matching the given key values."""
    return {key: stats for key, stats in summary.items()
            if all(key[KEYS.index(k)] == v for k, v in wanted.items())}


def stat(summary, **wanted):
    """Stats of the single group matching the key values, or None."""
    return next(iter(lookup(summary, **wanted).values()), None)


def read_meta(run_dir):
    meta = {}
    path = Path(run_dir) / "meta.txt"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                meta[key] = value
    return meta


# ---------------------------------------------------------------------------
# Formatting


def duration(ms):
    """Human duration of a value in ms."""
    if ms < 1:
        return f"{ms * 1000:,.0f} µs"
    if ms < 1000:
        return f"{ms:,.1f} ms" if ms < 100 else f"{ms:,.0f} ms"
    return f"{ms / 1000:,.1f} s" if ms < 100_000 else f"{ms / 1000:,.0f} s"


def size(value):
    for unit, factor in (("GB", 1e9), ("MB", 1e6), ("kB", 1e3)):
        if value >= factor:
            return f"{value / factor:,.2f} {unit}"
    return f"{value:,.0f} B"


def size_tick(value):
    """Axis label of a size: 100 MB, 1 GB."""
    for unit, factor in (("GB", 1e9), ("MB", 1e6), ("kB", 1e3)):
        if value >= factor:
            return f"{value / factor:g} {unit}"
    return f"{value:g} B"


def numeric(cell):
    return str(cell)[:1].isdigit() or str(cell)[:1] in "–-×"


def table(header, rows):
    """Markdown table; columns of numbers are right-aligned."""
    align = ["---:" if rows and all(numeric(row[i]) for row in rows) else "---"
             for i in range(len(header))]
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(align) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Charts (matplotlib, imported only when charts are drawn)


def pyplot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.family": "sans-serif", "font.size": 9,
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "text.color": INK, "axes.labelcolor": INK_2, "axes.titlecolor": INK,
        "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": AXIS,
    })
    return plt


def style(ax, grid_axis="y"):
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left" if grid_axis == "x" else "bottom"].set_color(AXIS)
    ax.spines["bottom" if grid_axis == "x" else "left"].set_visible(False)
    ax.tick_params(which="both", length=0)


def log_axis(ax, formatter):
    """Log scale with readable labels at the decades, no minor ticks."""
    from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator
    ax.set_xscale("log")
    ax.xaxis.set_major_locator(LogLocator(base=10))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: formatter(v)))


def dot(ax, x, y, db):
    """A median marker: >= 8 px, 2 px surface ring."""
    ax.plot(x, y, "o", markersize=8, color=COLORS[db], markeredgecolor=SURFACE,
            markeredgewidth=2, zorder=3)


def bar_labels(ax, bars, formatter):
    """Value on the cap of each column."""
    for bar in bars:
        height = bar.get_y() + bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, height, formatter(bar.get_height()),
                ha="center", va="bottom", fontsize=8, color=INK)


def legend(fig, databases, extra=(), dots=False):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    if dots:
        handles = [Line2D([], [], marker="o", linestyle="", markersize=8, color=COLORS[db],
                          label=LABELS[db]) for db in databases]
    else:
        handles = [Patch(color=COLORS[db], label=LABELS[db]) for db in databases]
    handles += list(extra)
    fig.legend(handles=handles, loc="upper right", frameon=False, ncol=len(handles))


def save(fig, path):
    fig.savefig(path, dpi=160)
    import matplotlib.pyplot as plt
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Part A (YCSB)


def caches_of(summary):
    return sorted({k[KEYS.index("cache")] for k in summary if k[KEYS.index("cache")]},
                  key=lambda c: (c != "warm", c))


def databases_of(summary):
    return [db for db in DATABASES if any(k[0] == db for k in summary)]


def ycsb_tables(summary):
    caches = caches_of(summary)
    workloads = sorted({k[KEYS.index("workload")] for k in summary})
    databases = databases_of(summary)
    by_cache = len(caches) > 1
    tables = []
    for phase in ("run", "load"):
        rows = []
        for workload in workloads:
            for cache in caches:
                row = [workload_label(workload)] + ([cache] if by_cache else [])
                for db in databases:
                    s = stat(summary, database=db, workload=workload, phase=phase,
                             operation="OVERALL", cache=cache, metric="throughput_ops_s")
                    row.append(f"{s['median']:,.0f} [{s['min']:,.0f} – {s['max']:,.0f}]" if s else "–")
                rows.append(row)
        tables.append(Table(
            f"Throughput, {phase} phase", ["Workload"] + (["Cache"] if by_cache else [])
            + [LABELS[db] for db in databases], rows,
            "Operations per second, higher is better: median of the repetitions [min – max]."
            + ("" if by_cache else f" {caches[0].capitalize()} cache." if caches else "")))

    rows = []
    for workload in workloads:
        operations = sorted({k[KEYS.index("operation")] for k in
                             lookup(summary, workload=workload, phase="run")} - {"OVERALL"})
        for operation in operations:
            for cache in caches:
                row = [workload_label(workload), operation] + ([cache] if by_cache else [])
                for db in databases:
                    for metric in ("latency_avg_us", "latency_p95_us", "latency_p99_us"):
                        s = stat(summary, database=db, workload=workload, phase="run",
                                 operation=operation, cache=cache, metric=metric)
                        row.append(f"{s['median']:,.0f}" if s else "–")
                rows.append(row)
    tables.append(Table(
        "Latency per operation, run phase",
        ["Workload", "Operation"] + (["Cache"] if by_cache else [])
        + [f"{LABELS[db]} {m}" for db in databases for m in ("avg", "p95", "p99")], rows,
        "Microseconds per operation, lower is better: average, 95th and 99th percentiles "
        "of each repetition, median of the repetitions."))

    rows = []
    for key, s in lookup(summary, metric="failed").items():
        failed = s["mean"] * s["n"]
        if failed:
            done = stat(summary, database=key[0], workload=key[1], phase=key[3],
                        operation=key[4], cache=key[5], metric="operations")
            rows.append([workload_label(key[1]), key[3], key[4], LABELS[key[0]], f"{failed:,.0f}",
                         f"{done['mean'] * done['n']:,.0f}" if done else "–"])
    if rows:
        tables.append(Table("Failed operations", ["Workload", "Phase", "Operation", "Database",
                                                  "Failed", "Of"], rows,
                            "Summed over the repetitions. They must be mentioned in the report "
                            "(run.log has their return codes, CONFLICT for instance)."))
    return tables


def ycsb_throughput_chart(out, summary, workloads, databases, caches):
    plt = pyplot()
    images = []
    for phase in ("run", "load"):
        fig, axes = plt.subplots(1, len(caches), squeeze=False, sharey=True,
                                 figsize=(max(5, 1.1 * len(workloads) + 2) * len(caches), 3.8))
        for ax, cache in zip(axes[0], caches):
            width = 0.26
            for i, db in enumerate(databases):
                xs, ys, low, high = [], [], [], []
                for j, workload in enumerate(workloads):
                    s = next(iter(lookup(summary, database=db, workload=workload, phase=phase,
                                         operation="OVERALL", cache=cache,
                                         metric="throughput_ops_s").values()), None)
                    if s:
                        xs.append(j + (i - (len(databases) - 1) / 2) * (width + 0.04))
                        ys.append(s["median"])
                        low.append(s["median"] - s["min"])
                        high.append(s["max"] - s["median"])
                bars = ax.bar(xs, ys, width, color=COLORS[db], yerr=[low, high],
                              error_kw={"ecolor": INK_2, "elinewidth": 1, "capsize": 0})
                for bar, extra in zip(bars, high):
                    ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + extra,
                            f"{bar.get_height():,.0f}", ha="center", va="bottom",
                            fontsize=7, color=INK)
            ax.set_xticks(range(len(workloads)), [w.replace("workload", "") .upper() for w in workloads])
            ax.set_xlabel("YCSB workload")
            ax.set_title(f"{cache} cache" if len(caches) > 1 else "", loc="left")
            style(ax)
        axes[0][0].set_ylabel("operations / second (median, min–max)")
        legend(fig, databases)
        fig.suptitle(f"YCSB throughput, {phase} phase (higher is better)", x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.92))
        images.append(save(fig, out / f"ycsb_throughput_{phase}.png"))
    return images


def ycsb_latency_chart(out, summary, workloads, databases):
    plt = pyplot()
    fig, axes = plt.subplots(1, len(workloads), squeeze=False, sharey=True,
                             figsize=(max(6, 2.4 * len(workloads)), 3.8))
    for ax, workload in zip(axes[0], workloads):
        operations = sorted({k[KEYS.index("operation")] for k in
                             lookup(summary, workload=workload, phase="run", cache="warm")} - {"OVERALL"})
        width = 0.26
        for i, db in enumerate(databases):
            xs, ys = [], []
            for j, operation in enumerate(operations):
                s = next(iter(lookup(summary, database=db, workload=workload, phase="run",
                                     operation=operation, cache="warm",
                                     metric="latency_p95_us").values()), None)
                if s:
                    xs.append(j + (i - (len(databases) - 1) / 2) * (width + 0.04))
                    ys.append(s["median"])
            ax.bar(xs, ys, width, color=COLORS[db])
        ax.set_xticks(range(len(operations)),
                      [o.replace("READ-MODIFY-WRITE", "RMW") for o in operations], fontsize=8)
        ax.set_title(workload.replace("workload", "workload ").upper().replace("WORKLOAD ", "Workload "),
                     loc="left")
        style(ax)
    axes[0][0].set_ylabel("p95 latency, µs (lower is better)")
    legend(fig, databases)
    fig.suptitle("YCSB 95th percentile latency per operation, run phase, warm cache",
                 x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    return [save(fig, out / "ycsb_latency_p95.png")]


# ---------------------------------------------------------------------------
# Part B (DBLP)


def query_groups(summary, cache):
    """[(query, database, variant, stats)] of the query latencies."""
    found = []
    for query in QUERIES:
        for db in DATABASES:
            for variant in VARIANTS:
                s = next(iter(lookup(summary, database=db, workload=query, variant=variant,
                                     phase="query", cache=cache, metric="latency_ms").values()), None)
                if s:
                    found.append((query, db, variant, s))
    return found


def dblp_tables(summary):
    tables = []
    databases = databases_of(summary)
    warm = {(q, db, v): s for q, db, v, s in query_groups(summary, "warm")}
    for cache in ("warm", "cold"):
        groups = query_groups(summary, cache)
        if not groups:
            continue
        rows = []
        for q, db, v, s in groups:
            row = [q, LABELS[db], v, s["n"], duration(s["median"]), duration(s["p95"]),
                   duration(s["min"]), duration(s["max"])]
            if cache == "cold":
                w = warm.get((q, db, v))
                row.append(f"×{s['median'] / w['median']:,.1f}" if w else "–")
            rows.append(row)
        tables.append(Table(
            f"Query latency, {cache} cache",
            ["Query", "Database", "Variant", "n", "Median", "p95", "Min", "Max"]
            + (["Median cold / warm"] if cache == "cold" else []), rows,
            "Time of one execution, lower is better. n: executions (parameters × repetitions)."
            + (" Right after a restart of the database." if cache == "cold" else "")))

    builds = lookup(summary, phase="index_build", metric="duration_s")
    if builds:
        rows = []
        for key, s in builds.items():
            db, name, variant, operation = key[0], key[1], key[2], key[4]
            size_stats = stat(summary, database=db, workload=name, variant=variant,
                              phase="index_build", metric="size_bytes")
            disk = stat(summary, database=db, workload=name, phase="disk", variant="index",
                        operation=operation, metric="file_bytes")
            rows.append([name, LABELS[db], operation, f"{s['median']:,.1f} s",
                         size(size_stats["median"]) if size_stats else "–",
                         size(disk["median"]) if disk else "–"])
        tables.append(Table("Index builds", ["Index", "Database", "Implementation", "Build time",
                                             "Size after build", "Size after compaction"], rows,
                            "Each index built alone, on the loaded data."))

    disk = lookup(summary, phase="disk", metric="file_bytes")
    if disk:
        rows = []
        for db in databases:
            for state in ("noindex", "index"):
                parts = {k[1] + (f" ({k[4]})" if k[1] not in ("data", "_id") else ""): s["median"]
                         for k, s in lookup(summary, database=db, phase="disk", variant=state,
                                            metric="file_bytes").items()}
                if parts:
                    detail = ", ".join(f"{name} {size(v)}" for name, v in parts.items())
                    rows.append([LABELS[db], "data only" if state == "noindex" else "data + indexes",
                                 size(sum(parts.values())), detail])
        tables.append(Table("Disk usage after compaction", ["Database", "Content", "Total", "Detail"],
                            rows, "Sizes of the files on disk."))

    writes = lookup(summary, workload="writes", metric="latency_ms")
    if writes:
        rows = []
        for db in databases:
            for state in ("noindex", "index"):
                row = [LABELS[db], "without" if state == "noindex" else "with"]
                for operation in ("insert", "update", "delete"):
                    w = stat(summary, database=db, variant=state, phase="write",
                             operation=operation, metric="latency_ms")
                    r = stat(summary, database=db, variant=state, phase="index_refresh",
                             operation=operation, metric="latency_ms")
                    row.append((duration(w["median"]) if w else "–")
                               + (f" + {duration(r['median'])} refresh" if r else ""))
                rows.append(row)
        tables.append(Table("Writes", ["Database", "Secondary indexes", "Insert", "Update", "Delete"],
                            rows, "Time of one batch of documents, median of the repetitions. "
                                  "CouchDB brings its views up to date when they are read: "
                                  "\"+ … refresh\" is that time, to add to its write time."))

    ingest = lookup(summary, workload="ingest", metric="duration_s")
    if ingest:
        tables.append(Table("Ingestion of the whole file", ["Database", "Duration"],
                            [[LABELS[k[0]], f"{s['median']:,.0f} s"] for k, s in ingest.items()]))
    return tables


def dblp_query_chart(out, summary, databases):
    """One panel per query, a horizontal bar per (database, variant):
    median latency, whisker to the p95; log scale (0.3 ms to minutes)."""
    plt = pyplot()
    groups = query_groups(summary, "warm")
    queries = [q for q in QUERIES if any(g[0] == q for g in groups)]
    heights = [sum(1 for g in groups if g[0] == q) for q in queries]
    fig, axes = plt.subplots(len(queries), 1, sharex=True, squeeze=False,
                             gridspec_kw={"height_ratios": heights},
                             figsize=(8, 0.42 * sum(heights) + 0.55 * len(queries) + 1))
    low = min(g[3]["min"] for g in groups)
    for ax, query in zip(axes[:, 0], queries):
        rows = [g for g in groups if g[0] == query]
        for i, (_, db, variant, s) in enumerate(rows):
            ax.hlines(i, s["min"], s["p95"], color=INK_2, linewidth=1)
            dot(ax, s["median"], i, db)
            ax.text(s["p95"] * 1.3, i, duration(s["median"]), va="center", fontsize=8, color=INK)
        ax.set_yticks(range(len(rows)), [f"{LABELS[db]} · {v}" for _, db, v, _ in rows], fontsize=8)
        ax.set_ylim(len(rows) - 0.5, -0.5)
        ax.set_title(query, loc="left", fontsize=9)
        style(ax, grid_axis="x")
    ax = axes[-1, 0]
    log_axis(ax, duration)
    ax.set_xlim(left=10 ** math.floor(math.log10(low)), right=max(g[3]["p95"] for g in groups) * 20)
    ax.set_xlabel("latency per execution, log scale (dot: median; line: min to p95)")
    legend(fig, databases, dots=True)
    fig.suptitle("DBLP query latency, warm cache (lower is better)", x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    return save(fig, out / "dblp_query_latency.png")


def dblp_cold_chart(out, summary, databases):
    """Cold / warm ratio of the median latency, per (query, variant)."""
    plt = pyplot()
    warm = {(q, db, v): s for q, db, v, s in query_groups(summary, "warm")}
    pairs = [(q, db, v, s["median"] / warm[(q, db, v)]["median"])
             for q, db, v, s in query_groups(summary, "cold") if (q, db, v) in warm]
    fig, ax = plt.subplots(figsize=(8, 0.32 * len(pairs) + 1.4))
    for i, (q, db, v, ratio) in enumerate(pairs):
        ax.barh(i, ratio - 1, left=1, height=0.6, color=COLORS[db])
        ax.text(max(ratio, 1) * 1.08, i, f"×{ratio:,.1f}", va="center", fontsize=8, color=INK)
    ax.set_yticks(range(len(pairs)), [f"{q} · {LABELS[db]} · {v}" for q, db, v, _ in pairs], fontsize=8)
    ax.invert_yaxis()
    ax.axvline(1, color=AXIS, linewidth=1)
    log_axis(ax, lambda v: f"×{v:g}")
    ax.set_xlabel("median latency cold / warm, log scale (×1: no difference)")
    style(ax, grid_axis="x")
    legend(fig, databases)
    fig.suptitle("DBLP queries right after a restart of the database", x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    return save(fig, out / "dblp_cold_warm.png")


def dblp_index_chart(out, summary, databases):
    """Build time and size after compaction, per (index, database, implementation)."""
    plt = pyplot()
    items = []
    for key, s in lookup(summary, phase="index_build", metric="duration_s").items():
        db, name, variant, operation = key[0], key[1], key[2], key[4]
        disk = next(iter(lookup(summary, database=db, workload=name, phase="disk", variant="index",
                                operation=operation, metric="file_bytes").values()), None)
        built = next(iter(lookup(summary, database=db, workload=name, variant=variant,
                                 phase="index_build", metric="size_bytes").values()), None)
        items.append((name, db, operation, s["median"],
                      (disk or built or {"median": 0})["median"]))
        compacted = disk is not None
    items.sort(key=lambda i: (i[0], DATABASES.index(i[1]), i[2]))
    seconds = lambda v: f"{v:,.0f} s" if v >= 10 else f"{v:,.1f} s"
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(9, 0.38 * len(items) + 1.5))
    for ax, column, label, formatter in (
            (axes[0], 3, "build time, log scale", seconds),
            (axes[1], 4, "size on disk, " + ("after compaction" if compacted else "right after the build")
             + ", log scale", size)):
        tick = size_tick if formatter is size else seconds
        for i, item in enumerate(items):
            dot(ax, item[column], i, item[1])
            ax.text(item[column] * 1.35, i, formatter(item[column]), va="center", fontsize=8, color=INK)
        log_axis(ax, tick)
        values = [i[column] for i in items]
        ax.set_xlim(10 ** math.floor(math.log10(min(values))), max(values) * 8)
        ax.set_xlabel(label)
        style(ax, grid_axis="x")
    axes[0].set_yticks(range(len(items)), [f"{n} · {o}" for n, _, o, _, _ in items], fontsize=8)
    axes[0].set_ylim(len(items) - 0.5, -0.5)
    legend(fig, databases, dots=True)
    fig.suptitle("DBLP secondary indexes: cost of the build, space used", x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    return save(fig, out / "dblp_indexes.png")


def dblp_writes_chart(out, summary, databases):
    """Median latency of a batch, per operation, without and with indexes;
    CouchDB's index refresh stacked on its writes."""
    from matplotlib.patches import Patch
    plt = pyplot()
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(9, 3.6))
    operations = ("insert", "update", "delete")
    width = 0.26
    for ax, state in zip(axes, ("noindex", "index")):
        for i, db in enumerate(databases):
            for j, operation in enumerate(operations):
                x = j + (i - (len(databases) - 1) / 2) * (width + 0.04)
                w = next(iter(lookup(summary, database=db, variant=state, phase="write",
                                     operation=operation, metric="latency_ms").values()), None)
                r = next(iter(lookup(summary, database=db, variant=state, phase="index_refresh",
                                     operation=operation, metric="latency_ms").values()), None)
                if w:
                    ax.bar(x, w["median"], width, color=COLORS[db])
                if r:
                    ax.bar(x, r["median"], width, bottom=w["median"] if w else 0,
                           color=COLORS[db], alpha=0.4, edgecolor=SURFACE, linewidth=2)
                total = (w["median"] if w else 0) + (r["median"] if r else 0)
                if total:
                    ax.text(x, total, duration(total), ha="center", va="bottom", fontsize=7, color=INK)
        ax.set_xticks(range(len(operations)), operations)
        ax.set_title("without secondary indexes" if state == "noindex" else "with the indexes",
                     loc="left")
        style(ax)
    axes[0].set_ylabel("ms per batch (median, lower is better)")
    refresh = Patch(color=COLORS["couchdb"], alpha=0.4, label="CouchDB: index refresh")
    legend(fig, databases, [refresh] if "couchdb" in databases else [])
    fig.suptitle("DBLP writes, one batch of documents", x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.88))
    return save(fig, out / "dblp_writes.png")


# ---------------------------------------------------------------------------


def charts(part, out, summary):
    """Draws the charts of a part into out; their paths."""
    out.mkdir(parents=True, exist_ok=True)
    databases = databases_of(summary)
    if part == "ycsb":
        caches = caches_of(summary)
        workloads = sorted({k[KEYS.index("workload")] for k in summary})
        return (ycsb_throughput_chart(out, summary, workloads, databases, caches)
                + ycsb_latency_chart(out, summary, workloads, databases))
    images = []
    if query_groups(summary, "warm"):
        images.append(dblp_query_chart(out, summary, databases))
    if query_groups(summary, "cold"):
        images.append(dblp_cold_chart(out, summary, databases))
    if lookup(summary, phase="index_build", metric="duration_s"):
        images.append(dblp_index_chart(out, summary, databases))
    if lookup(summary, workload="writes", metric="latency_ms"):
        images.append(dblp_writes_chart(out, summary, databases))
    return images
