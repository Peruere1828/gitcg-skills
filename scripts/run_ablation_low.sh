#!/usr/bin/env bash
# 2026-12-09 low-effort spot check: does the evolved library still matter when
# the in-game model is allowed to reason?  chefmao is the stage where the
# effort=none base is 7/50 and effort=low is 47/50 (same v6 library), so it is
# the natural ceiling test.  Seeds 201-220 are fresh.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
SEEDS=${SEEDS:-$(seq -s, 201 208)}
OUT=${OUT:-data/runs/ablation_low}
COMMON="--stages chefmao --seeds $SEEDS --workers 8 --stage-rules --stage-decks configs/stage_decks.json --model DeepSeek-Flash --reasoning low"
mkdir -p "$OUT" data/logs

run () {
  local name="$1"; shift
  echo "=== low/$name start $(date -Is) ==="
  "$PY" -m skillloop.run "$@" --out "$OUT/$name.jsonl" \
    >>"data/logs/ablation_low_$name.log" 2>&1
  echo "=== low/$name exit=$? $(date -Is) ==="
}

run llm_empty --group llm_empty $COMMON
run dynamic_201_208 --group dynamic --library data/skills/dyn_v4 --loadout reports/loadouts/v4 $COMMON
echo "=== low all done $(date -Is) ==="
