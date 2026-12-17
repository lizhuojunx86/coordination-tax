from __future__ import annotations

import json
import os
import shlex
import subprocess
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from typing import Callable, Protocol

from .budget import Price
from .model import CallResult, Usage


class Executor(Protocol):
    lane: str
    price: Price
    max_out_tokens: int

    def call(self, system: str, prompt: str, workdir: str | None = None) -> CallResult: ...


@dataclass
class ApiExecutor:
    """Any OpenAI-compatible /chat/completions endpoint (DeepSeek, OpenRouter, OpenAI).

    The key is read from an environment variable by name, never from config files.
    """

    lane: str
    base_url: str
    model: str
    key_env: str
    price: Price
    max_out_tokens: int = 4096
    timeout_s: int = 600
    extra_body: dict | None = None

    def call(self, system: str, prompt: str, workdir: str | None = None) -> CallResult:
        key = os.environ.get(self.key_env)
        if not key:
            raise RuntimeError(f"env var {self.key_env} is not set for lane {self.lane}")
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": self.max_out_tokens,
            **(self.extra_body or {}),
        }
        req = urllib.request.Request(
            self.base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )
        t0 = time.monotonic()
        with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
            data = json.loads(r.read())
        wall = time.monotonic() - t0
        u = data.get("usage") or {}
        cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
        if cached is None:
            cached = u.get("prompt_cache_hit_tokens", 0)  # DeepSeek field name
        usage = Usage(u.get("prompt_tokens", 0), u.get("completion_tokens", 0), cached or 0)
        text = data["choices"][0]["message"].get("content") or ""
        return CallResult(text, usage, wall)


@dataclass
class CommandExecutor:
    """Runs any CLI that prints one JSON object:
    {"output": str, "tokens_in": int, "tokens_out": int, "tokens_cached": int}

    Placeholders in cmd: {prompt_file} {system_file} {workdir}.
    Intended for a thin wrapper around agent-dispatch, written after checking the
    repo on site (see README, "On-site verification").
    """

    lane: str
    cmd: str
    price: Price
    max_out_tokens: int = 8192
    timeout_s: int = 3600

    def call(self, system: str, prompt: str, workdir: str | None = None) -> CallResult:
        with tempfile.TemporaryDirectory() as td:
            pf, sf = os.path.join(td, "prompt.txt"), os.path.join(td, "system.txt")
            open(pf, "w", encoding="utf-8").write(prompt)
            open(sf, "w", encoding="utf-8").write(system)
            cmd = self.cmd.format(
                prompt_file=shlex.quote(pf),
                system_file=shlex.quote(sf),
                workdir=shlex.quote(workdir or os.getcwd()),
            )
            t0 = time.monotonic()
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=self.timeout_s)
            wall = time.monotonic() - t0
        if r.returncode != 0:
            raise RuntimeError(f"{self.lane} exit {r.returncode}: {r.stderr[-500:]}")
        d = json.loads(r.stdout.strip().splitlines()[-1])
        usage = Usage(d.get("tokens_in", 0), d.get("tokens_out", 0), d.get("tokens_cached", 0))
        return CallResult(d.get("output", ""), usage, wall)


@dataclass
class FakeExecutor:
    """Deterministic offline executor for tests and dry runs. Costs nothing."""

    lane: str
    respond: Callable[[str, str], str]
    price: Price
    max_out_tokens: int = 1000
    latency_s: float = 0.0
    out_tokens: int = 100

    def call(self, system: str, prompt: str, workdir: str | None = None) -> CallResult:
        if self.latency_s:
            time.sleep(self.latency_s)
        return CallResult(
            self.respond(system, prompt),
            Usage(tokens_in=len(system) + len(prompt), tokens_out=self.out_tokens),
            self.latency_s,
        )


def build_executor(lane: str, cfg: dict) -> Executor:
    p = cfg.get("price")
    if not p or any(p.get(k) is None for k in ("input", "output", "cached_input")):
        raise ValueError(
            f"lane {lane}: price missing. Fill USD per 1M tokens from the provider's "
            "pricing page before running; the budget guard refuses to guess."
        )
    price = Price(p["input"], p["output"], p["cached_input"])
    kind = cfg.get("kind", "api")
    if kind == "api":
        return ApiExecutor(
            lane=lane,
            base_url=cfg["base_url"],
            model=cfg["model"],
            key_env=cfg["key_env"],
            price=price,
            max_out_tokens=cfg.get("max_out_tokens", 4096),
            extra_body=cfg.get("extra_body"),
        )
    if kind == "command":
        return CommandExecutor(lane=lane, cmd=cfg["cmd"], price=price,
                               max_out_tokens=cfg.get("max_out_tokens", 8192))
    raise ValueError(f"lane {lane}: unknown kind {kind!r}")
