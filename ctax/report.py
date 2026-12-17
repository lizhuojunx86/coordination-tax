from __future__ import annotations

import csv
import json
import statistics as st
from collections import defaultdict
from pathlib import Path


def load_runs(path: str | Path) -> list[dict]:
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def aggregate(runs: list[dict]) -> list[dict]:
    """One row per (lane, tier, merge, n). Ratios are against n=1 in the same lane and tier."""
    from .runner import record_merge

    cells: dict[tuple, list[dict]] = defaultdict(list)
    for r in runs:
        cells[(r["lane"], r["tier"], record_merge(r), r["n_agents"])].append(r)

    rows = []
    for (lane, tier, merge, n), rs in sorted(cells.items()):
        passes = [r for r in rs if r["passed"]]
        tokens = [r["tokens_in"] + r["tokens_out"] for r in rs]
        cost = sum(r["cost_usd"] for r in rs)
        orch = sum(r["orchestration_tokens"] for r in rs)
        rows.append({
            "lane": lane, "tier": tier, "merge": merge, "n_agents": n, "runs": len(rs),
            "pass_rate": round(len(passes) / len(rs), 3),
            "median_wall_s": round(st.median(r["wall_s"] for r in rs), 2),
            "median_tokens": int(st.median(tokens)),
            "total_cost_usd": round(cost, 4),
            "cost_per_pass_usd": round(cost / len(passes), 4) if passes else None,
            "orchestration_share": round(orch / sum(tokens), 3) if sum(tokens) else 0.0,
            "errors": sum(1 for r in rs if r.get("error")),
        })

    base = {(r["lane"], r["tier"]): r for r in rows if r["n_agents"] == 1}
    for r in rows:
        b = base.get((r["lane"], r["tier"]))
        r["speedup_vs_1"] = r["token_mult_vs_1"] = r["pass_delta_vs_1"] = None
        if b:
            if r["median_wall_s"] > 0:
                r["speedup_vs_1"] = round(b["median_wall_s"] / r["median_wall_s"], 2)
            if b["median_tokens"]:
                r["token_mult_vs_1"] = round(r["median_tokens"] / b["median_tokens"], 2)
            r["pass_delta_vs_1"] = round(r["pass_rate"] - b["pass_rate"], 3)
    return rows


COLS = ["lane", "tier", "merge", "n_agents", "runs", "pass_rate", "pass_delta_vs_1", "median_wall_s",
        "speedup_vs_1", "median_tokens", "token_mult_vs_1", "cost_per_pass_usd",
        "orchestration_share", "errors"]


def to_markdown(rows: list[dict]) -> str:
    lines = ["| " + " | ".join(COLS) + " |", "|" + "---|" * len(COLS)]
    for r in rows:
        lines.append("| " + " | ".join("—" if r.get(c) is None else str(r[c]) for c in COLS) + " |")
    return "\n".join(lines)


def write_csv(rows: list[dict], path: str | Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS + ["total_cost_usd"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
