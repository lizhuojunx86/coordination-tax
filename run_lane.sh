#!/usr/bin/env bash
# Usage: [CTAX_LANE=deepseek-flash] run_lane.sh OUT_FILE CAP_USD [extra ctax args...]
# Needs CTAX_DEEPSEEK_KEY in the environment, or CTAX_KEYFILE pointing at a file whose
# first line starting with "sk-" is the key. The key is never printed.
set -euo pipefail
cd "$(dirname "$0")"
if [ -z "${CTAX_DEEPSEEK_KEY:-}" ]; then
  CTAX_DEEPSEEK_KEY="$(grep -m1 '^sk-' "${CTAX_KEYFILE:?set CTAX_DEEPSEEK_KEY or CTAX_KEYFILE}" | tr -d '\r\n ')"
  export CTAX_DEEPSEEK_KEY
fi
out="$1"; cap="$2"; shift 2
exec python3 -m ctax run --lanes lanes.json --lane "${CTAX_LANE:-deepseek-flash}" --cap "$cap" --out "$out" "$@"
