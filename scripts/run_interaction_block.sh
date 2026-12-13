#!/usr/bin/env bash
# 2026-12-13 block I: does the skill library still matter when the agent thinks?
#
# The thinking block showed plan_low (one low-effort call per round) at 84% and
# full low at 98% with the curated library. This block reruns the same keys
# without any library:
#   plan_low_empty : --plan-effort low, group llm_empty, seeds 253-264 (144)
#   low_empty      : --reasoning low,    group llm_empty, seeds 253-258 (72)
# so the interaction is paired with plan_low / low on identical (stage, seed).
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1

STAGES=blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner
OUT=data/runs/thinking
mkdir -p "$OUT" data/logs
say () { echo "$(date -Is) $*"; }
BASE="--group llm_empty --stages $STAGES --stage-rules --stage-decks configs/stage_decks.json --model DeepSeek-Flash --workers 8"

say "=== interaction block start ==="

say "=== plan_low_empty start ==="
"$PY" -m skillloop.run $BASE --seeds "$(seq -s, 253 264)" --plan-effort low \
  --out "$OUT/plan_low_empty.jsonl" >> data/logs/thinking_plan_low_empty.log 2>&1
say "=== plan_low_empty exit=$? ==="

say "=== low_empty start ==="
"$PY" -m skillloop.run $BASE --seeds "$(seq -s, 253 258)" --reasoning low \
  --out "$OUT/low_empty.jsonl" >> data/logs/thinking_low_empty.log 2>&1
say "=== low_empty exit=$? ==="

say "=== interaction block done ==="
