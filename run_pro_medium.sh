#!/usr/bin/env bash
# Medium set on deepseek-pro: LLM merge then concat, one shared $10 cap. Run it where a
# background process survives (a plain terminal), not inside a sandbox that kills it.
cd "$(dirname "$0")"
export CTAX_LANE=deepseek-pro MPLCONFIGDIR=/tmp/mpl
OUT=results/medium_deepseek-pro.jsonl
for m in llm concat; do
  ./run_lane.sh "$OUT" 10 --tasks tasks.medium.json --ns 1,2,4,8 --reps 3 --merge "$m" --parallel 12
done
echo DONE
