"""Curve figure for the write-up. Needs matplotlib (the only non-stdlib piece, optional)."""
from __future__ import annotations

from collections import defaultdict


def plot_curves(rows: list[dict], path: str, lane: str | None = None) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    lanes = sorted({r["lane"] for r in rows})
    lane = lane or lanes[0]
    # One series per (tier, merge): the shared n=1 baseline plus that merge's n>1 rows.
    base: dict[str, dict] = {}
    multi: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        if r["lane"] != lane:
            continue
        if r["n_agents"] == 1:
            base[r["tier"]] = r
        else:
            multi[(r["tier"], r.get("merge", "llm"))].append(r)
    series = {}
    for (tier, merge), rs in multi.items():
        label = f"{tier}" if {m for (_, m) in multi} == {"llm"} else f"{tier} / {merge}"
        series[label] = ([base[tier]] if tier in base else []) + rs

    panels = [
        ("speedup_vs_1", "Speed-up vs 1 agent (×)", "ideal"),
        ("token_mult_vs_1", "Token multiple vs 1 agent (×)", "ideal"),
        ("pass_rate", "Pass rate", None),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6), constrained_layout=True)
    for ax, (key, title, ref) in zip(axes, panels):
        for label in sorted(series):
            pts = sorted((r["n_agents"], r[key]) for r in series[label] if r.get(key) is not None)
            if pts:
                ls = ":" if label.endswith("/ concat") else "-"
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", ls=ls, label=label)
        ns = sorted({r["n_agents"] for r in rows if r["lane"] == lane})
        if ref and ns:
            ax.plot(ns, ns, ls="--", lw=1, color="grey", label="linear")
        ax.set_xscale("log", base=2)
        ax.set_xticks(ns, [str(n) for n in ns])
        ax.set_xlabel("Agents (N)")
        ax.set_title(title, fontsize=10)
        if key == "pass_rate":
            ax.set_ylim(0, 1.05)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(frameon=False, fontsize=8)
    fig.suptitle(f"Coordination tax — lane {lane}", fontsize=11)
    fig.savefig(path, dpi=150)
    plt.close(fig)
