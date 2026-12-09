#!/usr/bin/env bash
# Fresh replication block for the key comparison: the 12 stages whose v6
# loadout injects a learned stage_specific skill.  Seeds 213-220 are unused.
# llm_empty vs dynamic, 96 games each.  Combine with the 144 pairs from
# seeds 201-212 via analyze_ablation --arm name=path1,path2.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
STAGES=${STAGES:-blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner}
SEEDS=${SEEDS:-$(seq -s, 213 220)}
OUT=${OUT:-data/runs/ablation3}
COMMON="--stages $STAGES --seeds $SEEDS --workers 8 --stage-rules --stage-decks configs/stage_decks.json --model DeepSeek-Flash"
mkdir -p "$OUT" data/logs
run () {
  local name="$1"; shift
  echo "=== repl/$name start $(date -Is) ==="
  "$PY" -m skillloop.run "$@" --out "$OUT/$name.jsonl" >>"data/logs/ablation3_$name.log" 2>&1
  echo "=== repl/$name exit=$? $(date -Is) ==="
}
run llm_empty --group llm_empty $COMMON
run dynamic --group dynamic --library data/skills/dyn_v4 --loadout reports/loadouts/v4 $COMMON
echo "=== repl all done $(date -Is) ==="
