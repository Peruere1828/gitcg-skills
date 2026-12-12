#!/usr/bin/env bash
# 2026-12-11 block P: mixed thinking vs continuous thinking vs no thinking.
#
# Same 12 stages, seeds 253-264, same library and loadout (curated stage-specific
# skills), so only the thinking mode differs:
#   plain      : --reasoning none, no plan                (cheap baseline)
#   round_plan : per-round note refreshed in the first decision of the round,
#                echoed into the next decisions' user message (no extra call)
#   plan_low   : one extra call per round at effort=low writes the round route;
#                the route enters every decision's user message; actions stay none
#   low        : every decision thinks at effort=low      (ceiling)
#
# Order: cheap -> expensive.  If the provider degrades during the day, the
# thinking arms run later and are biased *against*; a win is conservative.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1

STAGES=blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner
SEEDS=$(seq -s, 253 264)
OUT=data/runs/thinking
mkdir -p "$OUT" data/logs
say () { echo "$(date -Is) $*"; }
COMMON="--group dynamic --stages $STAGES --seeds $SEEDS --stage-rules --stage-decks configs/stage_decks.json --library data/skills/dyn_v4 --loadout reports/loadouts/v4_ss_only --model DeepSeek-Flash --workers 8"

say "=== thinking block start ==="

say "=== plain start ==="
"$PY" -m skillloop.run $COMMON --out "$OUT/plain.jsonl" >> data/logs/thinking_plain.log 2>&1
say "=== plain exit=$? ==="

say "=== round_plan start ==="
"$PY" -m skillloop.run $COMMON --round-plan --out "$OUT/round_plan.jsonl" \
  >> data/logs/thinking_round_plan.log 2>&1
say "=== round_plan exit=$? ==="

say "=== plan_low start ==="
"$PY" -m skillloop.run $COMMON --plan-effort low --out "$OUT/plan_low.jsonl" \
  >> data/logs/thinking_plan_low.log 2>&1
say "=== plan_low exit=$? ==="

say "=== low start ==="
"$PY" -m skillloop.run $COMMON --reasoning low --out "$OUT/low.jsonl" \
  >> data/logs/thinking_low.log 2>&1
say "=== low exit=$? ==="

say "=== thinking block done ==="
