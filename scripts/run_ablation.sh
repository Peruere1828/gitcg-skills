#!/usr/bin/env bash
# 2026-12-09 library-level ablation (Qoder decisions, effort=none).
# Arms differ only in the skill library / loadout:
#   llm_empty  : no library
#   dynamic    : dyn_v4 v6, loadout v6 (evolved stage skills + strategies)
#   placebo    : dyn_v4 v6 with stage-specific names/descriptions swapped
#                across stages (same ids/conditions/total text budget)
#   static     : static_v1 v3, loadout v3 (hand-written strategies only)
# Paired per (stage, seed); seeds 201-212 are fresh.
# Arm order is deliberate: llm_empty, dynamic, placebo, static. Stop the driver
# after dynamic if the primary effect is null.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
SEEDS=${SEEDS:-$(seq -s, 201 212)}
OUT=${OUT:-data/runs/ablation2}
COMMON="--stages all --seeds $SEEDS --workers 8 --stage-rules --stage-decks configs/stage_decks.json --model DeepSeek-Flash"
mkdir -p "$OUT" data/logs

run () {
  local name="$1"; shift
  echo "=== $name start $(date -Is) ==="
  "$PY" -m skillloop.run "$@" --out "$OUT/$name.jsonl" \
    >>"data/logs/ablation2_$name.log" 2>&1
  echo "=== $name exit=$? $(date -Is) ==="
}

run llm_empty --group llm_empty $COMMON
run dynamic --group dynamic --library data/skills/dyn_v4 --loadout reports/loadouts/v4 $COMMON
run placebo --group dynamic --library data/skills/dyn_v6_placebo --loadout reports/loadouts/v4 $COMMON
run static --group static --library data/skills/static_v1 --loadout reports/loadouts/v2 $COMMON
echo "=== all done $(date -Is) ==="
