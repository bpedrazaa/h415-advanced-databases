"""Scaling series: the benchmark at 1K, 10K, 100K and 1M objects.

A point is one run of a `bench/presets/sizes/<size>.toml` preset: its YCSB part
plus its DBLP part. This reads every such run in results/, takes the median of
each measurement, fits it against the dataset size on a log-log scale and writes
series.csv (the values), fits.csv (slope and R2), points.csv (the runs behind
them) and scaling.png. It writes no report.

    uv run python3 analysis/scaling.py [--results DIR] [--out DIR]

The output defaults to <results>/<stamp>_scaling/. A point contributes to the
series of the parts it has, so a series can start later than 1K.
"""

import argparse
import csv
import datetime
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bench import output, report  # noqa: E402

SIZES_CONFIG = "bench/presets/sizes/"
PARTS = ("ycsb", "dblp")
DATABASES = ("mongodb", "couchdb", "postgres")
LABELS = {"mongodb": "MongoDB", "couchdb": "CouchDB", "postgres": "PostgreSQL (baseline)"}
# Slots 1-3 of the same validated categorical palette (blue, orange, green).
COLORS = {"mongodb": "#2a78d6", "couchdb": "#eb6834", "postgres": "#2f9e44"}
COLUMNS = ("series", "part", "database", "size", "n", "variant", "median", "unit")
FIT_COLUMNS = ("series", "part", "database", "fit", "n", "slope", "r2",
               "first_size", "last_size", "growth_per_doubling", "missing_sizes")
POINT_COLUMNS = ("size", "ycsb_run", "dblp_run", "ycsb_commit", "dblp_commit", "cpu",
                 "cpu_count", "power_ac", "power_profile", "cpu_governor",
                 "measurement_conditions")


@dataclass
class Series:
    """One measurement followed across the sizes."""
    key: str
    part: str
    label: str
    unit: str
    kind: str                       # ycsb | query | build
    workload: str = ""
    phase: str = ""
    operation: str = ""
    metric: str = ""


SERIES = [
    Series("ycsb_a_throughput", "ycsb", "YCSB A throughput", "ops/s", "ycsb",
           workload="workloada", phase="run", operation="OVERALL",
           metric="throughput_ops_s"),
    Series("ycsb_c_throughput", "ycsb", "YCSB C throughput", "ops/s", "ycsb",
           workload="workloadc", phase="run", operation="OVERALL",
           metric="throughput_ops_s"),
    Series("ycsb_a_read_p95", "ycsb", "YCSB A read p95", "µs", "ycsb",
           workload="workloada", phase="run", operation="READ",
           metric="latency_p95_us"),
    Series("ycsb_a_update_p95", "ycsb", "YCSB A update p95", "µs", "ycsb",
           workload="workloada", phase="run", operation="UPDATE",
           metric="latency_p95_us"),
    *[Series(query, "dblp", query, "ms", "query", workload=query)
      for query in report.QUERIES],
    Series("author_index_build", "dblp", "author index build", "s", "build",
           workload="author", phase="index_build", metric="duration_s"),
]
BY_KEY = {series.key: series for series in SERIES}

# The index behind author_search, one per database.
BUILD_OPERATION = {"mongodb": "author_1", "couchdb": "view", "postgres": "authors_gin"}

# The 1K point measures fixed overhead as much as growth; the fits are also
# reported without it.
BASE_SIZE = 1000


# ---------------------------------------------------------------------------
# Reading the runs


@dataclass
class Point:
    """One run of a size preset: its size and its parts."""
    size: int
    stamp: str = ""
    dirs: dict = field(default_factory=dict)        # part -> run directory
    metas: dict = field(default_factory=dict)       # part -> meta.txt
    summaries: dict = field(default_factory=dict)   # part -> report.summarize

    def summary(self, part):
        return self.summaries.get(part)


def run_stamp(directory):
    """2026-10-19_13-26-03_ycsb -> 2026-10-19_13-26-03."""
    name = Path(directory).name
    for part in PARTS:
        if name.endswith(f"_{part}"):
            return name[:-len(part) - 1]
    return name


def find_points(results_dir):
    """The scaling points in results/, smallest size first.

    The two parts of a size may come from different runs (a series that had to
    be resumed), so each part keeps its latest run of that size."""
    runs = {}       # (size, part) -> (stamp, directory, meta)
    sizes_of = {}   # stamp -> sizes seen, to report a config that disagrees
    for directory in sorted(Path(results_dir).iterdir()):
        if not directory.is_dir() or not (directory / output.RESULTS_NAME).is_file():
            continue
        meta = report.read_meta(directory)
        if not meta.get("config", "").startswith(SIZES_CONFIG):
            continue
        part = meta.get("part", "")
        if part not in PARTS:
            continue
        stamp = run_stamp(directory)
        size = int(meta["records"] if part == "ycsb" else meta["documents"])
        sizes_of.setdefault(stamp, set()).add(size)
        if (size, part) not in runs or stamp > runs[(size, part)][0]:
            runs[(size, part)] = (stamp, directory, meta)

    for stamp, sizes in sizes_of.items():
        if len(sizes) > 1:
            print(f"warning: {stamp} has parts of different sizes {sorted(sizes)}")

    points = {}
    for (size, part), (stamp, directory, meta) in sorted(runs.items()):
        point = points.setdefault(size, Point(size=size))
        point.stamp = max(point.stamp, stamp)
        point.dirs[part] = directory
        point.metas[part] = meta
        point.summaries[part] = report.summarize(output.read_results(
            directory / output.RESULTS_NAME))
    return sorted(points.values(), key=lambda point: point.size)


# ---------------------------------------------------------------------------
# The values of one point


def ycsb_at(point, db, series):
    """Stats of a YCSB series, or None."""
    return report.stat(point.summary("ycsb"), database=db, workload=series.workload,
                       phase=series.phase, operation=series.operation,
                       cache="warm", metric=series.metric)


def query_at(point, db, query):
    """Fastest variant of a query without its noindex run: (variant, stats)."""
    candidates = [
        (key[report.KEYS.index("variant")], stats)
        for key, stats in report.lookup(point.summary("dblp"), database=db,
                                        workload=query, phase="query",
                                        cache="warm", metric="latency_ms").items()
        if key[report.KEYS.index("variant")] != "noindex"]
    if not candidates:
        return None
    return min(candidates, key=lambda candidate: candidate[1]["median"])


def build_at(point, db, series):
    """Stats of the build of one index, or None."""
    return report.stat(point.summary("dblp"), database=db, workload=series.workload,
                       phase=series.phase, operation=BUILD_OPERATION[db],
                       metric=series.metric)


def measure(point, db, series):
    """(stats, variant) of a series at a point, or None."""
    if point.summary(series.part) is None:
        return None
    if series.part == "ycsb":
        stats = ycsb_at(point, db, series)
        return (stats, "") if stats else None
    if series.kind == "query":
        found = query_at(point, db, series.workload)
        return (found[1], found[0]) if found else None
    stats = build_at(point, db, series)
    return (stats, "index") if stats else None


# ---------------------------------------------------------------------------
# Fitting


def fit(points):
    """Least squares of log(y) = a + b log(x): (slope, intercept, r2)."""
    xs = [math.log(size) for size, _ in points]
    ys = [math.log(value) for _, value in points]
    n = len(points)
    mean_x, mean_y = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    if not sxx:
        return 0.0, mean_y, 1.0
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / sxx
    intercept = mean_y - slope * mean_x
    residual = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys))
    total = sum((y - mean_y) ** 2 for y in ys)
    return slope, intercept, (1 - residual / total) if total else 1.0


def fits_of(points):
    """{fit name: (slope, r2, n)} of the sizes available; needs two points."""
    fits = {}
    for name, kept in (("all", points), ("no_1k", [p for p in points if p[0] > BASE_SIZE])):
        if len(kept) >= 2:
            slope, _, r2 = fit(kept)
            fits[name] = (slope, r2, len(kept))
    return fits


# ---------------------------------------------------------------------------
# Output


def size_label(size):
    for factor, suffix in ((1e6, "M"), (1e3, "k")):
        if size >= factor:
            return f"{size / factor:g}{suffix}"
    return f"{size:g}"


def number(value):
    """Compact tick label; the unit lives in the axis label."""
    if value >= 10:
        return f"{value:,.0f}"
    return f"{value:.3f}".rstrip("0").rstrip(".")


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return path


def series_rows(points, values):
    rows = []
    for series in SERIES:
        for db in DATABASES:
            for point in points:
                found = values.get((series.key, db, point.size))
                if not found:
                    continue
                stats, variant = found
                rows.append({"series": series.key, "part": series.part, "database": db,
                             "size": point.size, "n": stats["n"], "variant": variant,
                             "median": f"{stats['median']:.6g}", "unit": series.unit})
    return rows


def fit_rows(points, values):
    rows = []
    for series in SERIES:
        for db in DATABASES:
            plotted = [(point.size, values[(series.key, db, point.size)][0]["median"])
                       for point in points if (series.key, db, point.size) in values]
            missing = sorted({point.size for point in points}
                             - {size for size, _ in plotted})
            for name, (slope, r2, n) in fits_of(plotted).items():
                rows.append({"series": series.key, "part": series.part, "database": db,
                             "fit": name, "n": n, "slope": f"{slope:.3f}",
                             "r2": f"{r2:.3f}", "first_size": plotted[0][0],
                             "last_size": plotted[-1][0],
                             "growth_per_doubling": f"{2 ** slope:.3f}",
                             "missing_sizes": " ".join(str(size) for size in missing)})
    return rows


def provenance_rows(points):
    """The machine and the conditions behind every point."""
    rows = []
    for point in points:
        ycsb = point.metas.get("ycsb", {})
        dblp = point.metas.get("dblp", {})
        meta = ycsb or dblp
        rows.append({
            "size": point.size,
            "ycsb_run": point.dirs["ycsb"].name if "ycsb" in point.dirs else "",
            "dblp_run": point.dirs["dblp"].name if "dblp" in point.dirs else "",
            "ycsb_commit": ycsb.get("git_commit", ""),
            "dblp_commit": dblp.get("git_commit", ""),
            "cpu": meta.get("cpu", ""),
            "cpu_count": meta.get("cpu_count", ""),
            "power_ac": meta.get("power_ac", ""),
            "power_profile": meta.get("power_profile", ""),
            "cpu_governor": meta.get("cpu_governor", ""),
            "measurement_conditions": meta.get("measurement_conditions", ""),
        })
    return rows


def dot(ax, x, y, db):
    """A median marker: >= 8 px, 2 px surface ring."""
    ax.plot(x, y, "o", markersize=8, color=COLORS[db], markeredgecolor=report.SURFACE,
            markeredgewidth=2, zorder=3)


def legend(figure, databases):
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], marker="o", linestyle="", markersize=8, color=COLORS[db],
                      label=LABELS[db]) for db in databases]
    figure.legend(handles=handles, loc="upper right", frameon=False, ncol=len(handles))


def plot(out, points, values):
    from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator

    plt = report.pyplot()
    drawn_series = [series for series in SERIES
                    if any((series.key, db, point.size) in values
                           for db in DATABASES for point in points)]
    columns = 4
    rows = math.ceil(len(drawn_series) / columns)
    figure, axes = plt.subplots(rows, columns, figsize=(13, 3.15 * rows), squeeze=False)
    low = min(point.size for point in points)
    high = max(point.size for point in points)

    for index, series in enumerate(drawn_series):
        ax = axes[index // columns][index % columns]
        drawn = 0
        plotted_values = []
        for db in DATABASES:
            plotted = [(point.size, values[(series.key, db, point.size)][0]["median"])
                       for point in points if (series.key, db, point.size) in values]
            if not plotted:
                continue
            drawn += 1
            plotted_values += [value for _, value in plotted]
            for size, value in plotted:
                dot(ax, size, value, db)
            note = LABELS[db]
            if len(plotted) >= 2:
                slope, intercept, r2 = fit(plotted)
                line = [plotted[0][0], plotted[-1][0]]
                ax.plot(line, [math.exp(intercept) * size ** slope for size in line], "--",
                        color=COLORS[db], linewidth=1.2, alpha=0.55, zorder=2)
                note = (f"{LABELS[db]} b={slope:.2f}"
                        + (f", R² {r2:.2f}" if len(plotted) >= 3 else ""))
            ax.text(0.04, 0.985 - 0.10 * (drawn - 1), note, transform=ax.transAxes,
                    fontsize=7.5, color=COLORS[db], va="top")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.xaxis.set_major_locator(LogLocator(base=10))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: size_label(value)))
        ax.yaxis.set_major_locator(LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: number(value)))
        ax.set_xlim(low / 1.8, high * 1.8)
        # The top 28% of the panel stays free for the slope notes.
        span = max(math.log10(max(plotted_values) / min(plotted_values)), 0.6) / 0.66
        top_edge = math.log10(max(plotted_values)) + 0.28 * span
        ax.set_ylim(10 ** (top_edge - span), 10 ** top_edge)
        ax.grid(True, which="major", color=report.GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(report.AXIS)
        ax.tick_params(which="both", length=0)
        ax.set_title(series.label, loc="left", fontsize=9)
        ax.set_ylabel(series.unit, fontsize=8)
        if index // columns == rows - 1:
            ax.set_xlabel("dataset size (documents)", fontsize=8)

    for spare in range(len(drawn_series), rows * columns):
        axes[spare // columns][spare % columns].set_visible(False)

    legend(figure, [db for db in DATABASES
                    if any((series.key, db, point.size) in values
                           for series in drawn_series for point in points)])
    figure.suptitle("Scaling of the medians, log-log (dashed: least-squares fit)",
                    x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0, 1, 0.95))
    return report.save(figure, Path(out) / "scaling.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", default=ROOT / "results", type=Path,
                        help="directory of the runs")
    stamp = f"{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}"
    parser.add_argument("--out", type=Path,
                        help="output directory (default: <results>/<stamp>_scaling)")
    args = parser.parse_args()
    if args.out is None:
        args.out = args.results / f"{stamp}_scaling"

    if not Path(args.results).is_dir():
        print(f"no run directory {args.results}")
        return 1

    points = find_points(args.results)
    if not points:
        print(f"no run of {SIZES_CONFIG} in {args.results}")
        return 1

    for field in ("git_commit", "cpu_governor", "power_ac", "measurement_conditions"):
        where = {}
        for point in points:
            for meta in point.metas.values():
                where.setdefault(meta.get(field, ""), set()).add(point.size)
        if len(where) > 1:
            parts = "; ".join(f"{value or 'missing'}: "
                              + ", ".join(f"{size:,}" for size in sorted(sizes))
                              for value, sizes in where.items())
            print(f"warning: the points disagree on {field} ({parts})")

    values = {}
    for point in points:
        for series in SERIES:
            for db in DATABASES:
                found = measure(point, db, series)
                if found:
                    values[(series.key, db, point.size)] = found

    for db in DATABASES:
        sizes = {size for (_, database, size) in values if database == db}
        absent = [point.size for point in points if point.size not in sizes] if sizes else []
        if absent:
            print(f"warning: {db} has no rows at " + ", ".join(f"{size:,}" for size in absent))

    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "series.csv", COLUMNS, series_rows(points, values))
    write_csv(args.out / "fits.csv", FIT_COLUMNS, fit_rows(points, values))
    write_csv(args.out / "points.csv", POINT_COLUMNS, provenance_rows(points))
    image = plot(args.out, points, values)

    print("sizes: " + ", ".join(f"{point.size:,}" + (f" ({', '.join(sorted(point.dirs))})"
                                                    if len(point.dirs) < 2 else "")
                                for point in points))
    for series in SERIES:
        lines = []
        for db in DATABASES:
            fits = fits_of([(point.size, values[(series.key, db, point.size)][0]["median"])
                            for point in points if (series.key, db, point.size) in values])
            if "all" in fits:
                slope, r2, n = fits["all"]
                text = f"{LABELS[db]} b={slope:+.2f} R²={r2:.2f} n={n}"
                if "no_1k" in fits:
                    text += f" (without 1K: b={fits['no_1k'][0]:+.2f})"
                lines.append(text)
            variants = {values[(series.key, db, point.size)][1] for point in points
                        if (series.key, db, point.size) in values}
            if len(variants) > 1:
                lines[-1] += f" variants: {', '.join(sorted(variants))}"
        if lines:
            print(f"  {series.key:<20} " + " · ".join(lines))
    print(f"wrote {args.out}/series.csv, fits.csv and {image.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
