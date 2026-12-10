#!/usr/bin/env bash
# Q2 mechanism arm: change only the skill-block header.  The default header says
# "可参考的技能（优先级低于关卡目标）"; the strong header says the learned advice
# must be followed unless it directly conflicts with the objective.  Same skills,
# same ids, same seeds, so this isolates priority framing.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
STAGES=${STAGES:-blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner}
SEEDS=${SEEDS:-$(seq -s, 201 208)}
OUT=${OUT:-data/runs/injection}
mkdir -p "$OUT" data/logs
echo "=== strong_header start $(date -Is) ==="
"$PY" -m skillloop.run --group dynamic --stages "$STAGES" --seeds "$SEEDS" \
  --workers 8 --stage-rules --stage-decks configs/stage_decks.json \
  --library data/skills/dyn_v4 --loadout reports/loadouts/v4 \
  --skills-header strong --model DeepSeek-Flash --out "$OUT/strong_header.jsonl" \
  >> data/logs/injection_strong_header.log 2>&1
echo "=== strong_header exit=$? $(date -Is) ==="
