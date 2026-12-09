#!/usr/bin/env bash
# Targeted placebo arm: only the 12 stages whose v6 loadout injects at least one
# learned stage_specific skill.  Same seeds (201-208) as the main dynamic arm so
# the content ablation is paired; 96 games instead of 192.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
STAGES=${STAGES:-blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner}
SEEDS=${SEEDS:-$(seq -s, 201 208)}
OUT=${OUT:-data/runs/ablation2}
COMMON="--stages $STAGES --seeds $SEEDS --workers 8 --stage-rules --stage-decks configs/stage_decks.json --model DeepSeek-Flash"
mkdir -p "$OUT" data/logs
echo "=== placebo start $(date -Is) ==="
"$PY" -m skillloop.run --group dynamic --library data/skills/dyn_v6_placebo \
  --loadout reports/loadouts/v4 $COMMON --out "$OUT/placebo.jsonl" \
  >> data/logs/ablation2_placebo.log 2>&1
echo "=== placebo exit=$? $(date -Is) ==="
