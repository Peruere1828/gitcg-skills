#!/usr/bin/env bash
# 2026-12-11 block S: how does the *selection method* change the outcome?
#
# Same 12 stages, seeds 241-252, same window and library (dyn_v4 v6):
#   llm_empty   : no skills
#   ss_only     : curated 2-3 stage-specific skills (the loadout planner's choice)
#   random3_a/b : 3 ids drawn uniformly from the 40-skill library (relevance ignored)
#   all40       : all 40 skills (no selection)
#
# Order: baseline, curated, random a, random b, all.  Curated runs early, so a
# within-day drift that favours later arms cannot manufacture a curated win.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1

STAGES=blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner
SEEDS=$(seq -s, 241 252)
OUT=data/runs/selection
mkdir -p "$OUT" data/logs
say () { echo "$(date -Is) $*"; }
COMMON="--stages $STAGES --seeds $SEEDS --stage-rules --stage-decks configs/stage_decks.json --model DeepSeek-Flash --workers 8"

say "=== selection block start ==="

say "=== empty start ==="
"$PY" -m skillloop.run --group llm_empty $COMMON --out "$OUT/empty.jsonl" \
  >> data/logs/selection_empty.log 2>&1
say "=== empty exit=$? ==="

say "=== ss_only start ==="
"$PY" -m skillloop.run --group dynamic --library data/skills/dyn_v4 \
  --loadout reports/loadouts/v4_ss_only $COMMON --out "$OUT/ss_only.jsonl" \
  >> data/logs/selection_ss_only.log 2>&1
say "=== ss_only exit=$? ==="

for arm in random3_a random3_b all40; do
  say "=== $arm start ==="
  "$PY" -m skillloop.run --group dynamic --library data/skills/dyn_v4 \
    --loadout "reports/loadouts/$arm" $COMMON --out "$OUT/$arm.jsonl" \
    >> "data/logs/selection_$arm.log" 2>&1
  say "=== $arm exit=$? ==="
done

say "=== selection block done ==="
