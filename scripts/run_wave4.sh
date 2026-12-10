#!/usr/bin/env bash
# 2026-12-10 wave 4: sequential 8-worker same-window arms, seeds 209-216.
#
# Two 4-worker processes halve throughput on this 6-core box, so the arms run
# as sequential blocks but all within one day/window. Empty runs first, which
# biases any within-day drift *against* the skill arm (conservative).
# The cross-day drift probe (empty Dec 9 vs empty today on seeds 209-212)
# bounds how much of the 2026-12-09/10 difference is provider drift.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1

STAGES=blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner
SEEDS=$(seq -s, 209 220)
OUT=data/runs/wave2
mkdir -p "$OUT" data/logs
say () { echo "$(date -Is) $*"; }
COMMON="--stages $STAGES --seeds $SEEDS --stage-rules --stage-decks configs/stage_decks.json --model DeepSeek-Flash --workers 8"

say "=== wave4 start ==="
say "=== empty_r start ==="
"$PY" -m skillloop.run --group llm_empty $COMMON \
  --out "$OUT/empty_r.jsonl" >> data/logs/wave2_empty_r.log 2>&1
say "=== empty_r exit=$? ==="

say "=== ss_only_r start ==="
"$PY" -m skillloop.run --group dynamic --library data/skills/dyn_v4 \
  --loadout reports/loadouts/v4_ss_only $COMMON \
  --out "$OUT/ss_only_r.jsonl" >> data/logs/wave2_ss_only_r.log 2>&1
say "=== ss_only_r exit=$? ==="

say "=== dynamic_r start ==="
"$PY" -m skillloop.run --group dynamic --library data/skills/dyn_v4 \
  --loadout reports/loadouts/v4 $COMMON \
  --out "$OUT/dynamic_r.jsonl" >> data/logs/wave2_dynamic_r.log 2>&1
say "=== dynamic_r exit=$? ==="

say "=== wave4 done ==="
