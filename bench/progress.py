"""Progress of a run, live and in results/progress.json.

The runner tells the tracker when each task of the plan starts and ends;
the clients report the progress of the items of a task with marker lines on
their output (`@@progress {"item": ..., "done": ..., "total": ...}`, see
dblp/common.progress), which the runner hands over. From the estimates of
the plan, the tracker shows:

  * the current step: its number, its label, its item, its own progress bar;
  * the whole run: progress (weighted by the estimated durations), time
    elapsed, time left and expected end. The time left is the estimate of
    what remains, corrected by the speed observed so far (a slower machine
    is slower everywhere);

in the terminal (a live display; plain lines when the output is not a
terminal), and in results/progress.json, which `uv run bench status` reads
from another terminal.
"""

import datetime
import json
import threading
import time
from pathlib import Path

from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn

from bench.plan import duration
from dblp import common

MARKER = "@@progress "
PROGRESS_FILE = common.ROOT_DIR / "results" / "progress.json"
STALE_AFTER = 180  # seconds without an update: the run has probably stopped


def parse_marker(line):
    """(item, done, total) of a progress line, or None."""
    if not line.startswith(MARKER):
        return None
    try:
        data = json.loads(line[len(MARKER):])
        return str(data["item"]), float(data["done"]), float(data["total"])
    except (ValueError, KeyError, TypeError):
        return None


class Tracker:

    def __init__(self, tasks, mode, source, path=PROGRESS_FILE, live=None):
        self.tasks = tasks
        self.mode, self.source = mode, source
        self.path = Path(path)
        self.runs = []
        self.total = sum(task.estimate for task in tasks) or 1.0
        self.index = -1
        self.completed_estimate = 0.0
        self.item_fraction = {}   # item key -> fraction done, current task
        self.current_item = ""
        self.started = time.monotonic()
        self.started_at = datetime.datetime.now()
        self.task_started = self.started
        self.history = []
        self.state = "running"
        self.lock = threading.RLock()
        self.last_write = 0.0
        self.last_line = 0.0
        self.console = Console(stderr=True, highlight=False)
        self.live = self.console.is_terminal if live is None else live
        self.progress = None
        if self.live:
            self.progress = Progress(TextColumn("{task.description}"),
                                     BarColumn(bar_width=None),
                                     TextColumn("{task.percentage:>3.0f}%"),
                                     TextColumn("{task.fields[info]}"),
                                     console=self.console, refresh_per_second=2, expand=True)
            self.step_bar = self.progress.add_task("", total=1.0, info="")
            self.total_bar = self.progress.add_task("", total=1.0, info="")
            self.progress.start()
        self.stop_ticker = threading.Event()
        self.ticker = threading.Thread(target=self._tick, daemon=True)
        self.ticker.start()

    # -- events --------------------------------------------------------------

    def start(self, index):
        with self.lock:
            self.index = index
            self.item_fraction = {}
            self.current_item = ""
            self.task_started = time.monotonic()
            self._refresh(force=True)
            if not self.live:
                self._line()

    def item(self, key, done, total):
        with self.lock:
            task = self.tasks[self.index]
            keys = [item.key for item in task.items]
            if key != self.current_item and self.current_item in keys:
                self.item_fraction[self.current_item] = 1.0  # the client moved on
            self.current_item = key
            if key in keys:
                self.item_fraction[key] = min(1.0, done / total) if total else 1.0
            self._refresh()

    def finish(self):
        with self.lock:
            task = self.tasks[self.index]
            self.completed_estimate += task.estimate
            self.history.append({"label": task.label, "estimate_s": round(task.estimate, 1),
                                 "actual_s": round(time.monotonic() - self.task_started, 1)})
            self._refresh(force=True)

    def flush(self):
        """Writes progress.json now (it is otherwise written every 2 s at most)."""
        with self.lock:
            self._refresh(force=True)

    def add_run(self, run_dir):
        with self.lock:
            self.runs.append(str(run_dir))

    def log(self, text):
        """A line of output, shown above the progress bars."""
        text = text.rstrip("\n")
        if self.live:
            self.progress.console.print(text, markup=False, highlight=False, soft_wrap=True)
        else:
            print(text, flush=True)

    def close(self, state):
        with self.lock:
            self.state = state
            self.stop_ticker.set()
            self._refresh(force=True)
            if self.progress:
                self.progress.stop()
        elapsed = duration(time.monotonic() - self.started)
        self.log(f"Run {state} after {elapsed}.")

    # -- computation ---------------------------------------------------------

    def task_fraction(self):
        if self.index < 0:
            return 0.0
        task = self.tasks[self.index]
        if task.items:
            done = sum(item.estimate * self.item_fraction.get(item.key, 0.0) for item in task.items)
            fraction = done / task.estimate if task.estimate else 0.0
        else:
            # No item to report on: the time spent against the estimate.
            elapsed = time.monotonic() - self.task_started
            fraction = elapsed / task.estimate if task.estimate else 0.0
        return min(fraction, 0.99)

    def snapshot(self):
        elapsed = time.monotonic() - self.started
        task = self.tasks[self.index] if self.index >= 0 else None
        done = self.completed_estimate + (task.estimate * self.task_fraction() if task else 0.0)
        if self.state != "running" and self.index == len(self.tasks) - 1:
            done = self.total
        # Correct the estimate of what remains by the speed observed so far.
        speed = elapsed / done if done > 60 else 1.0
        speed = min(max(speed, 0.2), 5.0)
        remaining = max(self.total - done, 0.0) * speed
        return {
            "mode": self.mode, "source": self.source, "runs": self.runs, "state": self.state,
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "step": self.index + 1, "steps": len(self.tasks),
            "current": task.label if task else "", "item": self.current_item,
            "step_percent": 100.0 if self.state == "finished" else round(100 * self.task_fraction(), 1),
            "step_elapsed_s": round(time.monotonic() - self.task_started, 1),
            "step_estimate_s": round(task.estimate, 1) if task else 0,
            "percent": round(100 * done / self.total, 1),
            "elapsed_s": round(elapsed, 1),
            "remaining_s": round(remaining, 1),
            "ends_at": (datetime.datetime.now() + datetime.timedelta(seconds=remaining)
                        ).isoformat(timespec="minutes"),
            "estimated_total_s": round(self.total, 1),
            "completed": self.history,
        }

    # -- output --------------------------------------------------------------

    def _refresh(self, force=False):
        snap = self.snapshot()
        if self.progress:
            item = f" · {snap['item']}" if snap["item"] else ""
            self.progress.update(
                self.step_bar, completed=snap["step_percent"] / 100,
                description=f"[{snap['step']}/{snap['steps']}] {snap['current']}{item}",
                info=f"{duration(snap['step_elapsed_s'])} / ~{duration(snap['step_estimate_s'])}")
            ends = snap["ends_at"][11:16]
            self.progress.update(
                self.total_bar, completed=snap["percent"] / 100,
                description=f"Total ({self.mode})",
                info=f"{duration(snap['elapsed_s'])} elapsed · ~{duration(snap['remaining_s'])} "
                     f"left · ends ~{ends}")
        now = time.monotonic()
        if force or now - self.last_write >= 2:
            self.last_write = now
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(snap, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8")
            temporary.replace(self.path)

    def _line(self):
        snap = self.snapshot()
        self.last_line = time.monotonic()
        print(f"[progress] step {snap['step']}/{snap['steps']} · {snap['percent']:.0f}% · "
              f"{duration(snap['elapsed_s'])} elapsed · ~{duration(snap['remaining_s'])} left · "
              f"{snap['current']}" + (f" · {snap['item']}" if snap["item"] else ""), flush=True)

    def _tick(self):
        """Keeps the times moving (and progress.json fresh) between events."""
        while not self.stop_ticker.wait(1.0):
            with self.lock:
                if self.index >= 0:
                    self._refresh()
                    if not self.live and time.monotonic() - self.last_line >= 60:
                        self._line()


def located(run):
    """The run directory of the snapshot, wherever it was filed."""
    directory = Path(run)
    if directory.exists():
        return str(directory)
    found = sorted((common.ROOT_DIR / "results").glob(f"*/{directory.name}"))
    return str(found[0]) if found else str(directory)


def status(path=PROGRESS_FILE):
    """Text describing the run recorded in progress.json."""
    path = Path(path)
    if not path.exists():
        return "No run in progress (results/progress.json does not exist)."
    snap = json.loads(path.read_text(encoding="utf-8"))
    updated = datetime.datetime.fromisoformat(snap["updated_at"])
    age = (datetime.datetime.now() - updated).total_seconds()
    lines = [
        f"Run {snap['mode']} ({snap['source']}), started {snap['started_at']}: {snap['state']}",
        f"Step {snap['step']}/{snap['steps']}: {snap['current']}"
        + (f" · {snap['item']}" if snap["item"] else "")
        + f" ({snap['step_percent']:.0f}%, {duration(snap['step_elapsed_s'])} / "
          f"~{duration(snap['step_estimate_s'])})",
        f"Total: {snap['percent']:.0f}% · {duration(snap['elapsed_s'])} elapsed · "
        f"~{duration(snap['remaining_s'])} left · ends ~{snap['ends_at'][11:16]}",
    ]
    if snap["runs"]:
        lines.append("Results: " + ", ".join(located(run) for run in snap["runs"]))
    if snap["state"] == "running" and age > STALE_AFTER:
        lines.append(f"WARNING: no update for {duration(age)}: the run has probably stopped.")
    return "\n".join(lines)
