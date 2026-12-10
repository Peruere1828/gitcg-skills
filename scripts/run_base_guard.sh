#!/usr/bin/env bash
# Q2 mechanism arm: force adherence.  --base-guard keeps the model's action only
# when it cites an injected skill; otherwise the deck expert plays.  If the
# skills are useful but the model under-follows them, this should beat the
# unguarded dynamic arm; if it is worse, the skill-guided actions themselves are
# the problem.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
STAGES=${STAGES:-blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner}
SEEDS=${SEEDS:-$(seq -s, 201 208)}
OUT=${OUT:-data/runs/injection}
mkdir -p "$OUT" data/logs
echo "=== base_guard start $(date -Is) ==="
"$PY" -m skillloop.run --group dynamic --stages "$STAGES" --seeds "$SEEDS" \
  --workers 8 --stage-rules --stage-decks configs/stage_decks.json \
  --library data/skills/dyn_v4 --loadout reports/loadouts/v4 --base-guard \
  --model DeepSeek-Flash --out "$OUT/base_guard.jsonl" \
  >> data/logs/injection_base_guard.log 2>&1
echo "=== base_guard exit=$? $(date -Is) ==="
