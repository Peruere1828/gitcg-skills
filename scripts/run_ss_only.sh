#!/usr/bin/env bash
# stage_specific-only layer ablation: keep every learned stage-specific skill and
# drop the generic strategy layer.  Same 12 stages and seeds 201-208 as top-1/5.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
STAGES=${STAGES:-blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner}
SEEDS=${SEEDS:-$(seq -s, 201 208)}
OUT=${OUT:-data/runs/injection}
mkdir -p "$OUT" data/logs
echo "=== ss_only start $(date -Is) ==="
"$PY" -m skillloop.run --group dynamic --stages "$STAGES" --seeds "$SEEDS" \
  --workers 8 --stage-rules --stage-decks configs/stage_decks.json \
  --library data/skills/dyn_v4 --loadout reports/loadouts/v4_ss_only \
  --model DeepSeek-Flash --out "$OUT/ss_only.jsonl" \
  >> data/logs/injection_ss_only.log 2>&1
echo "=== ss_only exit=$? $(date -Is) ==="
