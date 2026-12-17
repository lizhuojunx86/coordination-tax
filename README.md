# coordination-tax

Measures what adding agents buys: for each task and each team size N (1, 2, 4, 8),
it records five things — task tier, N, tokens, wall-clock time and pass/fail — and
reports speed-up, token multiple, quality change and cost per passed task against N=1.

Stdlib only (Python 3.10+; matplotlib only for `--plot`). No keys in any file.

Result in one paragraph: on jobs that take one agent seconds to minutes, split once by a
planner, extra agents almost never paid. Across 415 runs on DeepSeek Flash and V4 Pro the
best team was 1.38x faster than one agent (Flash, two agents, parallel work pasted
together), the best on Pro 1.14x; eight agents were slower than one on both models, and
up to 27% of team runs died at the planner. Charts: `docs/`.

Write-up: [The coordination tax: I measured what extra AI agents actually buy](https://dev.to/lizhuojunx86/the-coordination-tax-i-measured-what-extra-ai-agents-actually-buy-15c9) (dev.to).

## Design

- **N = 1**: one call solves the task.
- **N > 1**: a planner splits the task into N self-contained subtasks; N workers run
  in parallel threads; a merger writes the final answer. Planner + merger tokens are
  reported separately as `orchestration_share` — the coordination tax proper.
- **Quality** is binary and verifiable only (exact / contains / regex / shell command).
  No LLM-as-judge in v0.1: a judge would add its own cost and noise to the very
  numbers being measured.
- **Budget** is fail-closed. Before every call the guard reserves a worst-case cost
  (1 token per input character, full `max_out_tokens` out); if that would cross the
  cap, the call is not made. The cap counts every run already in `runs.jsonl`, so it
  holds across days and lanes if you keep one output file.
- **Resumable**: re-running skips (task, lane, N, rep) cells already recorded. Order
  is rep → task → shuffled N, so a budget stop never starves the N=8 cells.

## Run

```bash
export CTAX_DEEPSEEK_KEY=...              # or CTAX_KEYFILE=path; lanes.json is the config used here
# lanes.example.json is a blank template: fill model ids, key_env names and today's prices
python3 -m unittest tests/test_ctax.py    # 19 tests, offline, no API calls
python3 -m ctax run --tasks tasks.example.json --lanes lanes.json \
    --lane deepseek-flash --ns 1,2,4,8 --reps 3 --cap 100 --out runs.jsonl
python3 -m ctax report runs.jsonl --csv curve.csv --plot curve.png   # plot needs matplotlib
```

Medium set: `tasks.medium.json`, built by `tools/make_medium_tasks.py` (8 tasks, tier P =
parallelizable, Q = sequential). Options: `--merge llm|concat`, `--parallel K`,
`--deadline S`; every settled call is appended to `<out>.spend`, so the cap counts
runs killed mid-way.

Pilot size: 12 tasks (4 per tier) × 4 team sizes × 3 reps = 144 runs, 756 model calls
per lane. Every expected answer was computed, and every grader was checked to accept
the right answer and reject a near miss.

## Pilot result (2026-12-17, deepseek-flash = DeepSeek-V4.1-Flash-1214)

144 runs, $0.26 at peak-rate pricing, results in `results/`. Run in chunks
(`timeout 165 ./run_lane.sh ...`, repeated); resume makes chunking safe.

- No speed-up at any N: one agent answers in about 1 s; the planner and merger
  alone take longer, so N=2..8 ran 3-11x slower.
- Tokens grew 4-15x with N; planner + merger were 43-68% of all tokens.
- Quality never improved. 4 of 144 runs failed because the planner returned no
  JSON (all in tier M, N=4 or 8): coordination itself is a failure source.
- Reading: these tasks only measure the fixed cost of coordinating. Speed-up needs
  subtasks whose work time is much longer than planning + merging, which the medium set below supplies.

## Medium result (2026-12-17, deepseek-flash, 168 runs, $2.63)

One agent took 2-36 s per task (median 15 s on P, 11 s on Q) and passed every run.
Merge `llm` = a merger agent rewrites the answer; `concat` = worker outputs joined verbatim.

| Tier / merge | N=2 speed-up | N=4 | N=8 | Token multiple N=2 / 8 | Pass rate N=2 / 4 / 8 |
|---|---|---|---|---|---|
| P / concat | **1.38x** | 0.95x | 0.59x | 1.04 / 7.0 | 93% / 60% / 67% |
| P / llm | 0.53x | 0.63x | 0.51x | 2.1 / 3.9 | 100% / 93% / 80% |
| Q / concat | 0.34x | 0.52x | 0.28x | 2.4 / 8.4 | 100% / 78% / 67% |
| Q / llm | 0.42x | 0.35x | 0.22x | 2.4 / 9.2 | 100% / 100% / 100% |

- The only speed-up: parallelizable work, mechanical join, two agents. Best single
  task: p-utils8 at N=4 concat, 14.9 s -> 7.1 s.
- An LLM merger erases the gain on P: it re-writes everything the workers wrote.
- Sequential work is always slower (1.9-4.5x) and costlier; the merger keeps it
  correct, a mechanical join does not.
- Quality never rose above the single agent. 10 of 144 team runs died at the
  planner (bad JSON), 7 of them on the 6 KB ledger tasks: coordination is itself
  the main source of failure.
- Caveat: up to 24 runs were in flight at once, so latencies carry API load noise;
  all conditions were interleaved, so the noise is shared.

## Production reading: the agent-dispatch ledger (2026-12-17, read-only)

`agent-dispatch stats --json` over 359 real orders (311 impl, 48 research), $161.69:

- First-pass rate 55% (gpt-sol 79%, mimo 33%).
- Rework is the real tax: orders needing 3+ rounds (64) used 52% of all tokens,
  2-round orders (80) 29%, first-pass orders (170) only 19%.
- Review is cheap: 0.8% of tokens. Unlike the merger in the experiment, the
  reviewer reads a diff; it does not rewrite the work.
- Merge conflicts from parallel orders: 3 conflict_redo in the whole ledger.
- Production lanes, orders that overlapped another order in the same project vs
  ran alone (observational, the dispatcher chose what to parallelize):
  gpt-sol accepted 88% vs 79%, first-pass 91% vs 72%; mimo accepted 54% vs 79%.
- Not measured anywhere: the dispatcher's own (Claude) planning and acceptance
  tokens, the orchestration cost proper.

(agent-dispatch is my private dispatcher; these are its own `stats` numbers. Follow-up there:
`submit --group` links split orders, submit warns on overlapping scopes, `stats` reports
per-group parallel ratio.)

## Second model: deepseek-v4-pro (2026-12-17, 103 runs, $8.75 incl. killed runs)

Run with `run_pro_medium.sh` (background, $10 cap). The LLM-merge
phase was stopped after 30 runs so the concat phase got the budget; the guard then
stopped at a $1.25 margin because 12 parallel cells reserve worst case. Most cells
have 2 reps; LLM merge mostly 1. Results in `results/medium_deepseek-pro.jsonl`.

- One agent: median 139 s (P) / 81 s (Q), 9x Flash; passed P 100%, Q 67%. Both Q
  failures are q-expr hitting the 32,768-token output cap (thinking ran out), not
  a capability result.
- Flash's win did not repeat: P/concat N=2 0.84x. Best: 1.14x at N=4 for both
  P/concat (pass 42%) and P/llm (pass 100%, 7 runs). Everything at N=8 < 1x.
- Planner failures 23 of 85 team runs (27%) vs Flash 7%; 23 of 35 team failures.
- Same task, same config: 30-114 s wall (p-utils8 n=1), so Pro speed-ups ~1 +/- noise.

## License

MIT, see `LICENSE`.
