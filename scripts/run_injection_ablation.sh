#!/usr/bin/env bash
# Skill-count injection ablation: the same 12 stages with a learned
# stage_specific skill, seeds 201-208, but only the top-1 / top-3 loadout slots.
# Compare with the existing top-5 dynamic arm and the no-skill arm.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
STAGES=${STAGES:-blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner}
SEEDS=${SEEDS:-$(seq -s, 201 208)}
OUT=${OUT:-data/runs/injection}
COMMON="--group dynamic --stages $STAGES --seeds $SEEDS --workers 8 --stage-rules --stage-decks configs/stage_decks.json --library data/skills/dyn_v4 --model DeepSeek-Flash"
mkdir -p "$OUT" data/logs
run () {
  local name="$1"; shift
  echo "=== inject/$name start $(date -Is) ==="
  "$PY" -m skillloop.run $COMMON --loadout "$1" --out "$OUT/$name.jsonl" >>"data/logs/injection_$name.log" 2>&1
  echo "=== inject/$name exit=$? $(date -Is) ==="
}
run top1 reports/loadouts/v4_top1
run top3 reports/loadouts/v4_top3
echo "=== inject all done $(date -Is) ==="
