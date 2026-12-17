import json
import tempfile
import unittest
from pathlib import Path

from ctax.budget import BudgetExceeded, BudgetGuard, Price
from ctax.executors import FakeExecutor, build_executor
from ctax.grading import grade
from ctax.model import Task, Usage
from ctax.report import aggregate, load_runs
from ctax.runner import run_matrix, run_once

PRICE = Price(input=1.0, output=2.0, cached_input=0.1)  # test numbers, not real prices


def respond(system: str, prompt: str) -> str:
    if "coordinate a team" in system:
        n = int(system.split("team of ")[1].split()[0])
        return json.dumps({"subtasks": [f"part {i}" for i in range(n)]})
    return "ANSWER 42"


def fake(**kw):
    return FakeExecutor(lane="fake", respond=respond, price=PRICE, **kw)


TASKS = [
    Task(id="t1", tier="S", prompt="What is 6*7?", check={"type": "contains", "all": ["42"]}),
    Task(id="t2", tier="M", prompt="Say hello", check={"type": "exact", "answer": "hello"}),
]


class TestBudget(unittest.TestCase):
    def test_cost(self):
        self.assertAlmostEqual(PRICE.cost(Usage(1_000_000, 1_000_000, 500_000)), 0.5 + 0.05 + 2.0)

    def test_fail_closed(self):
        g = BudgetGuard(0.001)
        with self.assertRaises(BudgetExceeded):
            run_once(TASKS[0], fake(), 1, 0, g)
        self.assertEqual(g.spent, 0.0)
        self.assertEqual(g.reserved, 0.0)

    def test_matrix_stops_at_cap(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td, "runs.jsonl")
            g = BudgetGuard(0.01)
            n = run_matrix(TASKS, fake(), [1, 2, 4, 8], 3, g, out, log=lambda *_: None)
            self.assertLess(n, 24)
            self.assertLessEqual(g.spent, 0.01)


class TestRunner(unittest.TestCase):
    def test_solo_and_team(self):
        g = BudgetGuard(10)
        r1 = run_once(TASKS[0], fake(), 1, 0, g)
        r4 = run_once(TASKS[0], fake(), 4, 0, g)
        self.assertTrue(r1.passed and r4.passed)
        self.assertEqual(r1.calls, 1)
        self.assertEqual(r4.calls, 1 + 4 + 1)  # planner + workers + merger
        self.assertEqual(r1.orchestration_tokens, 0)
        self.assertGreater(r4.orchestration_tokens, 0)
        self.assertGreater(r4.tokens_in, r1.tokens_in)

    def test_bad_planner_is_recorded_not_raised(self):
        ex = FakeExecutor(lane="fake", respond=lambda s, p: "no json here", price=PRICE)
        r = run_once(TASKS[0], ex, 2, 0, BudgetGuard(10))
        self.assertFalse(r.passed)
        self.assertIn("planner", r.error)

    def test_parallel_workers_cut_wall_time(self):
        ex = fake(latency_s=0.2)
        g = BudgetGuard(10)
        r8 = run_once(TASKS[0], ex, 8, 0, g)
        # serial would be 10 * 0.2 = 2.0 s; parallel is planner + one worker wave + merger
        self.assertLess(r8.wall_s, 1.0)

    def test_resume_and_report(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td, "runs.jsonl")
            g = BudgetGuard(10)
            n1 = run_matrix(TASKS, fake(), [1, 2, 4], 2, g, out, log=lambda *_: None)
            n2 = run_matrix(TASKS, fake(), [1, 2, 4], 2, g, out, log=lambda *_: None)
            self.assertEqual((n1, n2), (12, 0))
            rows = aggregate(load_runs(out))
            self.assertEqual(len(rows), 6)
            s1 = next(r for r in rows if r["tier"] == "S" and r["n_agents"] == 1)
            s4 = next(r for r in rows if r["tier"] == "S" and r["n_agents"] == 4)
            m = next(r for r in rows if r["tier"] == "M" and r["n_agents"] == 1)
            self.assertEqual(s1["pass_rate"], 1.0)
            self.assertEqual(m["pass_rate"], 0.0)  # "ANSWER 42" != "hello"
            self.assertIsNone(m["cost_per_pass_usd"])
            self.assertGreater(s4["token_mult_vs_1"], 1.0)
            self.assertEqual(s4["pass_delta_vs_1"], 0.0)


class TestMergeAndParallel(unittest.TestCase):
    def test_concat_has_no_merger_call(self):
        r = run_once(TASKS[0], fake(), 4, 0, BudgetGuard(10), merge="concat")
        self.assertEqual(r.calls, 1 + 4)
        self.assertEqual(r.merge, "concat")
        self.assertTrue(r.passed)  # four "ANSWER 42" joined still contains 42

    def test_n1_shared_between_merges(self):
        from ctax.runner import spend_so_far

        with tempfile.TemporaryDirectory() as td:
            out = Path(td, "runs.jsonl")
            g = BudgetGuard(10)
            a = run_matrix(TASKS, fake(), [1, 2, 4], 2, g, out, log=lambda *_: None, merge="llm", parallel=4)
            b = run_matrix(TASKS, fake(), [1, 2, 4], 2, g, out, log=lambda *_: None, merge="concat", parallel=4)
            self.assertEqual((a, b), (12, 8))  # concat reuses the n=1 cells
            runs = load_runs(out)
            self.assertAlmostEqual(spend_so_far(out), sum(r["cost_usd"] for r in runs), places=5)
            merges = {(r["n_agents"] == 1, r["merge"]) for r in runs}
            self.assertEqual(merges, {(True, "none"), (False, "llm"), (False, "concat")})
            rows = aggregate(runs)
            self.assertEqual(len(rows), 2 * (1 + 2 + 2))

    def test_spend_log_counts_killed_runs(self):
        from ctax.runner import spend_so_far

        with tempfile.TemporaryDirectory() as td:
            out = Path(td, "runs.jsonl")
            out.write_text("")
            Path(td, "runs.jsonl.spend").write_text('{"cost": 1.5}\n{"cost": 0.25}\n')
            self.assertAlmostEqual(spend_so_far(out), 1.75)

    def test_old_records_default_to_llm(self):
        from ctax.runner import record_merge

        self.assertEqual(record_merge({"n_agents": 4}), "llm")
        self.assertEqual(record_merge({"n_agents": 1}), "none")


class TestGrading(unittest.TestCase):
    def test_kinds(self):
        self.assertTrue(grade({"type": "exact", "answer": "A  b"}, " a b "))
        self.assertTrue(grade({"type": "regex", "pattern": r"\d{3}"}, "x123"))
        self.assertTrue(grade({"type": "cmd", "cmd": 'grep -q 42 "$CTAX_OUTPUT"'}, "is 42"))
        self.assertFalse(grade({"type": "cmd", "cmd": 'grep -q 99 "$CTAX_OUTPUT"'}, "is 42"))
        with self.assertRaises(ValueError):
            grade({"type": "judge"}, "x")

    def test_tokens(self):
        chk = {"type": "tokens", "all": ["4170", "C-017"]}
        self.assertTrue(grade(chk, "Total: 4,170. Top customer is c-017."))
        self.assertFalse(grade(chk, "Total: 41700. Top customer is C-0171."))
        self.assertFalse(grade(chk, "Total: 4170.5, C-017"))


class TestConfig(unittest.TestCase):
    def test_missing_price_refused(self):
        with self.assertRaises(ValueError):
            build_executor("x", {"kind": "api", "base_url": "u", "model": "m", "key_env": "K",
                                 "price": {"input": None, "output": 1, "cached_input": 1}})

    def test_example_files_parse(self):
        root = Path(__file__).resolve().parent.parent
        lanes = json.loads((root / "lanes.example.json").read_text())
        tasks = json.loads((root / "tasks.example.json").read_text())
        self.assertIn("deepseek-flash", lanes)
        self.assertEqual(len(tasks["tasks"]), 12)
        tiers = [t["tier"] for t in tasks["tasks"]]
        self.assertEqual({t: tiers.count(t) for t in set(tiers)}, {"S": 4, "M": 4, "L": 4})


class TestPlot(unittest.TestCase):
    def test_plot_writes_png(self):
        try:
            import matplotlib  # noqa: F401
        except ImportError:
            self.skipTest("matplotlib not installed")
        from ctax.plot import plot_curves

        with tempfile.TemporaryDirectory() as td:
            out = Path(td, "runs.jsonl")
            run_matrix(TASKS, fake(), [1, 2, 4], 1, BudgetGuard(10), out, log=lambda *_: None)
            png = Path(td, "c.png")
            plot_curves(aggregate(load_runs(out)), str(png))
            self.assertGreater(png.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()


class TestMediumGraders(unittest.TestCase):
    """Each medium grader must accept a known-good answer and reject a plausible mistake."""

    ROOT = Path(__file__).resolve().parent.parent

    def _grade(self, task_id, output):
        tasks = {t["id"]: t for t in json.loads((self.ROOT / "tasks.medium.json").read_text())["tasks"]}
        return grade(tasks[task_id]["check"], output, str(self.ROOT))

    def test_code_graders(self):
        import sys

        sys.path.insert(0, str(self.ROOT / "tests"))
        from reference_solutions import BREAKS, SOLUTIONS

        ids = {"utils8": "p-utils8", "parsers5": "p-parsers5", "classes4": "p-classes4", "expr": "q-expr"}
        for key, code in SOLUTIONS.items():
            good = f"```python\n{code}\n```"
            old, new = BREAKS[key]
            self.assertIn(old, code, key)
            bad = good.replace(old, new)
            self.assertTrue(self._grade(ids[key], good), f"{key} reference rejected")
            self.assertFalse(self._grade(ids[key], bad), f"{key} broken copy accepted")

    def test_data_answers_recomputed_from_prompt(self):
        """Recompute every data answer from the CSV text that the model actually sees."""
        import csv
        import io
        from collections import Counter, defaultdict

        tasks = {t["id"]: t for t in json.loads((self.ROOT / "tasks.medium.json").read_text())["tasks"]}

        def rows_of(tid):
            text = tasks[tid]["prompt"].split("Ledger:\n", 1)[1]
            rs = list(csv.DictReader(io.StringIO(text)))
            for r in rs:
                r["qty"], r["amount"] = int(r["qty"]), int(r["amount"])
            return rs

        def argbest(d, f=max):
            return f(d, key=d.get)

        a = rows_of("p-data-a")
        amt_c, qty_s = defaultdict(int), defaultdict(int)
        for r in a:
            amt_c[r["customer"]] += r["amount"]; qty_s[r["sku"]] += r["qty"]
        exp_a = [sum(r["qty"] for r in a if r["sku"] == "SKU-C"), sum(r["region"] == "West" for r in a),
                 argbest(amt_c), sum(r["amount"] for r in a if r["date"][:7] == "2026-03"),
                 len({r["customer"] for r in a if r["sku"] == "SKU-H"}), argbest(qty_s, min)]
        self.assertEqual(tasks["p-data-a"]["check"]["all"], [str(x) for x in exp_a])

        b = rows_of("p-data-b")
        amt_s = defaultdict(int)
        for r in b:
            amt_s[r["sku"]] += r["amount"]
        exp_b = [sum(r["amount"] for r in b if r["region"] == "East"), sum(r["qty"] >= 15 for r in b),
                 argbest(amt_s), Counter(r["date"][:7] for r in b).most_common(1)[0][0],
                 sum(r["qty"] for r in b if r["customer"] == "C-007"),
                 max(r["amount"] for r in b if r["region"] == "South")]
        self.assertEqual(tasks["p-data-b"]["check"]["all"], [str(x) for x in exp_b])

        c = rows_of("q-ledger-chain")
        north = defaultdict(int)
        for r in c:
            if r["region"] == "North":
                north[r["customer"]] += r["amount"]
        x = argbest(north)
        xq = defaultdict(int)
        for r in c:
            if r["customer"] == x:
                xq[r["sku"]] += r["qty"]
        y = argbest(xq)
        z = sum(r["amount"] for r in c if r["sku"] == y)
        self.assertEqual(tasks["q-ledger-chain"]["check"]["all"], [x, y, str(z)])

    def test_critical_path_recomputed(self):
        import re as _re

        t = {t["id"]: t for t in json.loads((self.ROOT / "tasks.medium.json").read_text())["tasks"]}["q-critical-path"]
        fin = {}
        for m in _re.finditer(r"(T\d+): duration (\d+) days, after (.+)", t["prompt"]):
            preds = [] if m.group(3) == "nothing" else [p.strip() for p in m.group(3).split(",")]
            fin[m.group(1)] = max((fin[p] for p in preds), default=0) + int(m.group(2))
        self.assertEqual(len(fin), 24)
        self.assertTrue(grade(t["check"], str(max(fin.values()))))
        self.assertFalse(grade(t["check"], str(max(fin.values()) + 1)))
