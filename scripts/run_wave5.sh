#!/usr/bin/env bash
# 2026-12-10 wave 5: same-window placebo for the ss_only delivery.
#
# Same 2-3 skill ids / conditions / text budget per stage, but the name and
# description are swapped across stages (data/skills/dyn_v6_placebo). If the
# ss_only gain is content, placebo ~ empty; if it is "any 2-3 skill texts",
# placebo ~ ss_only.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1

STAGES=blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner
SEEDS=$(seq -s, 213 220)
OUT=data/runs/wave2
mkdir -p "$OUT" data/logs
echo "$(date -Is) === ss_placebo_r start ==="
"$PY" -m skillloop.run --group dynamic --stages "$STAGES" --seeds "$SEEDS" \
  --workers 8 --stage-rules --stage-decks configs/stage_decks.json \
  --library data/skills/dyn_v6_placebo --loadout reports/loadouts/v4_ss_only \
  --model DeepSeek-Flash --out "$OUT/ss_placebo_r.jsonl" \
  >> data/logs/wave2_ss_placebo_r.log 2>&1
echo "$(date -Is) === ss_placebo_r exit=$? ==="
