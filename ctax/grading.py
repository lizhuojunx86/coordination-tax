from __future__ import annotations

import re
import subprocess
from typing import Any


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def grade(check: dict[str, Any], output: str, workdir: str | None = None) -> bool:
    """Binary pass/fail. Only verifiable checks: no LLM-as-judge in v0.1.

    exact:    {"type": "exact", "answer": "..."}           normalised whole-output match
    contains: {"type": "contains", "all": ["a", "b"]}      every needle present
    regex:    {"type": "regex", "pattern": "..."}
    tokens:   {"type": "tokens", "all": ["4170", "C-017"]}  each appears as a whole token
              (case-insensitive; thousands separators in the output are ignored)
    cmd:      {"type": "cmd", "cmd": "pytest -q", "timeout": 600}  exit 0 in workdir
              (the output is written to $CTAX_OUTPUT file for the command to read)
    """
    kind = check.get("type")
    if kind == "exact":
        return _norm(output) == _norm(str(check["answer"]))
    if kind == "contains":
        o = _norm(output)
        return all(_norm(n) in o for n in check["all"])
    if kind == "tokens":
        o = re.sub(r"(?<=\d),(?=\d{3}\b)", "", output)
        return all(
            re.search(r"(?<![\w.-])" + re.escape(str(t)) + r"(?![\w-]|\.\d)", o, re.I) for t in check["all"]
        )
    if kind == "regex":
        return re.search(check["pattern"], output, re.S) is not None
    if kind == "cmd":
        import os
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(output)
            out_path = f.name
        try:
            r = subprocess.run(
                check["cmd"],
                shell=True,
                cwd=workdir,
                env={**os.environ, "CTAX_OUTPUT": out_path},
                timeout=check.get("timeout", 600),
                capture_output=True,
            )
            return r.returncode == 0
        except subprocess.TimeoutExpired:
            return False
        finally:
            os.unlink(out_path)
    raise ValueError(f"unknown check type: {kind!r}")
