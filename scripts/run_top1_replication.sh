#!/usr/bin/env bash
# Fresh top-1 replication: the same 12 stage-specific stages, unused seeds
# 213-220.  Runs BOTH the no-skill baseline and the top-1 arm on those seeds,
# so the replication is paired.  The first block (201-208) gave top-1 52/96 vs
# no-skill 44/96 (+8.3pp, p=0.14); this block checks whether the direction is
# stable before it is written into the verdict.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
STAGES=${STAGES:-blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner}
SEEDS=${SEEDS:-$(seq -s, 213 220)}
OUT=${OUT:-data/runs/injection}
COMMON="--stages $STAGES --seeds $SEEDS --workers 8 --stage-rules --stage-decks configs/stage_decks.json --model DeepSeek-Flash"
mkdir -p "$OUT" data/logs
run () {
  local name="$1"; shift
  echo "=== top1_repl/$name start $(date -Is) ==="
  "$PY" -m skillloop.run "$@" --out "$OUT/$name.jsonl" >>"data/logs/injection_top1_repl_$name.log" 2>&1
  echo "=== top1_repl/$name exit=$? $(date -Is) ==="
}
run empty_213_220 --group llm_empty $COMMON
run top1_213_220 --group dynamic --library data/skills/dyn_v4 \
  --loadout reports/loadouts/v4_top1 $COMMON
echo "=== top1_repl all done $(date -Is) ==="
