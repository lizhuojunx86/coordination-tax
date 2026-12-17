from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .budget import BudgetGuard
from .executors import build_executor
from .model import load_tasks
from .report import aggregate, load_runs, to_markdown, write_csv
from .runner import MERGES, run_matrix, spend_so_far


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="ctax", description="coordination-tax experiment")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run")
    r.add_argument("--tasks", required=True)
    r.add_argument("--lanes", required=True, help="lanes JSON (no keys inside)")
    r.add_argument("--lane", required=True)
    r.add_argument("--ns", default="1,2,4,8")
    r.add_argument("--reps", type=int, default=3)
    r.add_argument("--cap", type=float, required=True, help="total USD cap, counted across resumes")
    r.add_argument("--out", default="runs.jsonl")
    r.add_argument("--merge", choices=MERGES, default="llm",
                   help="llm: a merger agent integrates; concat: worker outputs joined verbatim")
    r.add_argument("--parallel", type=int, default=1, help="cells run at once")
    r.add_argument("--deadline", type=float, help="stop starting new cells after this many seconds")

    s = sub.add_parser("report")
    s.add_argument("runs")
    s.add_argument("--csv")
    s.add_argument("--plot", help="PNG path; needs matplotlib")
    s.add_argument("--plot-lane")

    a = p.parse_args(argv)
    if a.cmd == "run":
        lanes = json.loads(Path(a.lanes).read_text(encoding="utf-8"))
        ex = build_executor(a.lane, lanes[a.lane])
        out = Path(a.out)
        spent = spend_so_far(out)
        if spent >= a.cap:
            print(f"cap ${a.cap} already used (${spent:.2f} in {out})", file=sys.stderr)
            return 2
        guard = BudgetGuard(a.cap - spent)
        n = run_matrix(load_tasks(a.tasks), ex, [int(x) for x in a.ns.split(",")], a.reps, guard, out,
                       merge=a.merge, parallel=a.parallel, deadline_s=a.deadline)
        print(f"wrote {n} runs; spent this session ${guard.spent:.4f}; total ${spent + guard.spent:.4f}")
        return 0

    rows = aggregate(load_runs(a.runs))
    print(to_markdown(rows))
    if a.csv:
        write_csv(rows, a.csv)
    if a.plot:
        from .plot import plot_curves

        plot_curves(rows, a.plot, a.plot_lane)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
