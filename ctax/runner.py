from __future__ import annotations

import json
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from .budget import BudgetExceeded, BudgetGuard
from .executors import Executor
from .grading import grade
from .model import RunRecord, Task, Usage

SOLO_SYSTEM = "You are a careful expert. Solve the task completely. Give the final answer only."

PLANNER_SYSTEM = (
    "You coordinate a team of {n} workers who cannot talk to each other. "
    "Split the task into exactly {n} independent subtasks that together cover it. "
    'Reply with JSON only: {{"subtasks": ["...", "..."]}}. Each subtask must be self-contained.'
)

WORKER_SYSTEM = (
    "You are one worker on a team. Do only your subtask, completely. "
    "Return your result only, no commentary."
)

# Used when there is no merger: the workers' outputs are joined verbatim.
WORKER_SYSTEM_CONCAT = (
    "You are one worker on a team. Do only your subtask, completely. Your output will be "
    "joined verbatim with the other workers' outputs to form the final answer, with no editing, "
    "so give only your part, in final form, in the format the original task asks for."
)

MERGER_SYSTEM = (
    "You integrate workers' results into the final answer to the original task. "
    "Fix conflicts and gaps. Give the final answer only."
)

MERGES = ("llm", "concat")


def _est_cost(ex: Executor, system: str, prompt: str) -> float:
    # Conservative: one token per character in, full max_out_tokens out.
    return ex.price.cost(Usage(tokens_in=len(system) + len(prompt), tokens_out=ex.max_out_tokens))


class _Meter:
    """Wraps an executor: reserves budget, settles real cost, accumulates usage.

    on_spend is called with every settled cost as it happens, so spend survives a
    process that is killed mid-run.
    """

    def __init__(self, ex: Executor, guard: BudgetGuard, on_spend: Callable[[float], None] | None):
        self.ex, self.guard, self.on_spend = ex, guard, on_spend
        self.usage = Usage()
        self.cost = 0.0
        self.calls = 0
        self._lock = threading.Lock()

    def call(self, system: str, prompt: str, workdir: str | None):
        est = _est_cost(self.ex, system, prompt)
        self.guard.reserve(est)
        try:
            res = self.ex.call(system, prompt, workdir)
        except Exception:
            self.guard.settle(est, 0.0)  # failed call: assume unbilled, but see README caveat
            raise
        actual = self.ex.price.cost(res.usage)
        self.guard.settle(est, actual)
        if self.on_spend:
            self.on_spend(actual)
        with self._lock:
            self.usage = self.usage + res.usage
            self.cost += actual
            self.calls += 1
        return res


def _parse_subtasks(text: str, n: int) -> list[str]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("planner returned no JSON")
    subs = json.loads(m.group(0)).get("subtasks")
    if not isinstance(subs, list) or not subs or not all(isinstance(s, str) for s in subs):
        raise ValueError("planner JSON has no subtasks list")
    return subs[:n]


def run_once(
    task: Task,
    ex: Executor,
    n: int,
    rep: int,
    guard: BudgetGuard,
    merge: str = "llm",
    on_spend: Callable[[float], None] | None = None,
) -> RunRecord:
    if merge not in MERGES:
        raise ValueError(f"merge must be one of {MERGES}")
    meter = _Meter(ex, guard, on_spend)
    orch = Usage()
    t0 = time.monotonic()
    output, error = "", None
    try:
        if n == 1:
            output = meter.call(SOLO_SYSTEM, task.prompt, task.workdir).output
        else:
            plan = meter.call(PLANNER_SYSTEM.format(n=n), task.prompt, task.workdir)
            orch = orch + plan.usage
            subs = _parse_subtasks(plan.output, n)
            wsys = WORKER_SYSTEM if merge == "llm" else WORKER_SYSTEM_CONCAT
            with ThreadPoolExecutor(max_workers=len(subs)) as pool:
                futs = [
                    pool.submit(
                        meter.call,
                        wsys,
                        f"Original task:\n{task.prompt}\n\nYour subtask:\n{s}",
                        task.workdir,
                    )
                    for s in subs
                ]
                results = [f.result() for f in futs]
            if merge == "concat":
                output = "\n\n".join(r.output for r in results)
            else:
                joined = "\n\n".join(f"### Worker {i + 1}\n{r.output}" for i, r in enumerate(results))
                merged = meter.call(
                    MERGER_SYSTEM, f"Original task:\n{task.prompt}\n\nWorker results:\n{joined}", task.workdir
                )
                orch = orch + merged.usage
                output = merged.output
    except BudgetExceeded:
        raise
    except Exception as e:  # recorded as a failed run, not a crash
        error = f"{type(e).__name__}: {e}"[:500]
    wall = time.monotonic() - t0
    passed = error is None and grade(task.check, output, task.workdir)
    u = meter.usage
    return RunRecord(
        task_id=task.id, tier=task.tier, lane=ex.lane, n_agents=n, rep=rep, passed=passed,
        wall_s=round(wall, 3), tokens_in=u.tokens_in, tokens_out=u.tokens_out,
        tokens_cached=u.tokens_cached, cost_usd=round(meter.cost, 6), calls=meter.calls,
        orchestration_tokens=orch.total, error=error, merge="none" if n == 1 else merge,
    )


def record_merge(d: dict) -> str:
    """Merge label of a stored record; records from before v0.3 have none."""
    return d.get("merge") or ("none" if d["n_agents"] == 1 else "llm")


def _done_keys(out: Path) -> set[tuple]:
    if not out.exists():
        return set()
    keys = set()
    for line in out.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            keys.add((d["task_id"], d["lane"], d["n_agents"], d["rep"], record_merge(d)))
    return keys


def spend_so_far(out: str | Path) -> float:
    """Total spend: the per-call spend log if present (survives killed runs), else the runs."""
    out = Path(out)
    log = out.with_name(out.name + ".spend")
    src = log if log.exists() else out
    if not src.exists():
        return 0.0
    total = 0.0
    for line in src.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            total += d["cost"] if "cost" in d else d["cost_usd"]
    return total


def run_matrix(
    tasks: list[Task],
    ex: Executor,
    ns: list[int],
    reps: int,
    guard: BudgetGuard,
    out: str | Path,
    seed: int = 0,
    log=print,
    merge: str = "llm",
    parallel: int = 1,
    deadline_s: float | None = None,
) -> int:
    """Runs every (task, n, rep, merge) cell not already in `out`; resumable.

    Order: rep -> task -> shuffled n, so a budget stop never starves the large-n
    cells. With parallel > 1 that many cells run at once; each run's wall time is
    still measured on its own. n=1 cells are shared between merge strategies.
    deadline_s: stop starting new cells after this many seconds; running ones finish.
    """
    t_start = time.monotonic()
    out = Path(out)
    spend_log = out.with_name(out.name + ".spend")
    if not spend_log.exists() and out.exists():
        # Seed the spend log from earlier runs so the cap keeps counting them.
        with spend_log.open("w", encoding="utf-8") as f:
            for line in out.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    f.write(json.dumps({"cost": json.loads(line)["cost_usd"], "seed": True}) + "\n")
    done = _done_keys(out)
    rng = random.Random(seed)
    cells = []
    for rep in range(reps):
        for task in tasks:
            order = list(ns)
            rng.shuffle(order)
            for n in order:
                m_eff = "none" if n == 1 else merge
                if (task.id, ex.lane, n, rep, m_eff) not in done:
                    cells.append((task, n, rep))

    lock = threading.Lock()
    stop = threading.Event()
    written = 0

    def spend(cost: float) -> None:
        with lock, spend_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"cost": cost}) + "\n")

    def work(cell):
        nonlocal written
        task, n, rep = cell
        if stop.is_set():
            return
        if deadline_s is not None and time.monotonic() - t_start > deadline_s:
            return
        try:
            rec = run_once(task, ex, n, rep, guard, merge, spend)
        except BudgetExceeded as e:
            if not stop.is_set():
                log(f"budget stop: {e}")
            stop.set()
            return
        with lock, out.open("a", encoding="utf-8") as f:
            f.write(rec.to_json() + "\n")
            written += 1
        log(
            f"{task.id} n={n} {rec.merge} rep={rep} pass={rec.passed} "
            f"{rec.wall_s:.1f}s ${rec.cost_usd:.4f} left ${guard.remaining:.2f}"
        )

    if parallel <= 1:
        for c in cells:
            work(c)
            if stop.is_set():
                break
    else:
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            list(pool.map(work, cells))
    return written
