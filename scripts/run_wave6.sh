#!/usr/bin/env bash
# 2026-12-10 wave 6: extend the content-specificity (placebo) contrast to
# ~240 pairs on fresh held-out seeds.
#
# Block A (existing): seeds 213-220, 96 pairs  -> empty 40, ss 51, placebo 36.
# Block B (this run): seeds 221-232, 144 pairs -> same three arms.
#
# Order: placebo, ss_only, empty.  Block A ran ss first and placebo second;
# block B reverses the order, so a monotonic within-day drift cancels in the
# pooled estimate instead of inflating ss > placebo.
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1

STAGES=blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner
SEEDS=$(seq -s, 221 232)
OUT=data/runs/wave2
mkdir -p "$OUT" data/logs
say () { echo "$(date -Is) $*"; }
COMMON="--stages $STAGES --seeds $SEEDS --stage-rules --stage-decks configs/stage_decks.json --model DeepSeek-Flash --workers 8"

say "=== wave6 start ==="

say "=== ss_placebo_b start ==="
"$PY" -m skillloop.run --group dynamic --library data/skills/dyn_v6_placebo \
  --loadout reports/loadouts/v4_ss_only $COMMON \
  --out "$OUT/ss_placebo_b.jsonl" >> data/logs/wave6_ss_placebo_b.log 2>&1
say "=== ss_placebo_b exit=$? ==="

say "=== ss_only_b start ==="
"$PY" -m skillloop.run --group dynamic --library data/skills/dyn_v4 \
  --loadout reports/loadouts/v4_ss_only $COMMON \
  --out "$OUT/ss_only_b.jsonl" >> data/logs/wave6_ss_only_b.log 2>&1
say "=== ss_only_b exit=$? ==="

say "=== empty_b start ==="
"$PY" -m skillloop.run --group llm_empty $COMMON \
  --out "$OUT/empty_b.jsonl" >> data/logs/wave6_empty_b.log 2>&1
say "=== empty_b exit=$? ==="

say "=== wave6 done ==="
