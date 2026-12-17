from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Task:
    """One replayable task.

    tier: complexity label you assign (e.g. S / M / L), the first axis of the curve.
    parallelizable: your prior on whether the task splits cleanly; reported, not used for routing.
    check: how quality is judged, see grading.grade().
    """

    id: str
    tier: str
    prompt: str
    check: dict[str, Any]
    parallelizable: bool | None = None
    workdir: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_cached: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.tokens_in + other.tokens_in,
            self.tokens_out + other.tokens_out,
            self.tokens_cached + other.tokens_cached,
        )

    @property
    def total(self) -> int:
        return self.tokens_in + self.tokens_out


@dataclass
class CallResult:
    output: str
    usage: Usage
    wall_s: float


@dataclass
class RunRecord:
    task_id: str
    tier: str
    lane: str
    n_agents: int
    rep: int
    passed: bool
    wall_s: float
    tokens_in: int
    tokens_out: int
    tokens_cached: int
    cost_usd: float
    calls: int
    orchestration_tokens: int  # planner + merger, the "coordination tax" proper
    error: str | None = None
    merge: str = "none"  # "none" for n=1; "llm" (merger agent) or "concat" (mechanical join)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


def load_tasks(path: str | Path) -> list[Task]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tasks = [Task(**t) for t in data["tasks"]]
    ids = [t.id for t in tasks]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate task ids")
    return tasks
