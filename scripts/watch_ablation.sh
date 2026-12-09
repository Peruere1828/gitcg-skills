#!/usr/bin/env bash
# Re-run the four-arm analysis every 5 minutes while the ablation driver runs,
# so reports/ablation/qoder_library_ablation.{md,json} is always current.
# Stop when the driver prints "all done" (or after MAX_TICKS).
set -u
cd "$(dirname "$0")/.."
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
OUT=data/runs/ablation2
mkdir -p reports/ablation
TICKS=${MAX_TICKS:-48}
for _ in $(seq 1 "$TICKS"); do
  sleep 300
  args=()
  for arm in llm_empty dynamic placebo static; do
    [ -s "$OUT/$arm.jsonl" ] && args+=(--arm "$arm=$OUT/$arm.jsonl")
  done
  [ ${#args[@]} -ge 2 ] || continue
  "$PY" -m scripts.analyze_ablation \
    "${args[@]}" \
    --pairs llm_empty:dynamic,dynamic:placebo,llm_empty:static,dynamic:static,llm_empty:placebo \
    --split-reference dynamic \
    --library dyn=data/skills/dyn_v4/library.json \
    --json reports/ablation/qoder_library_ablation.json \
    --md reports/ablation/qoder_library_ablation.md \
    >> data/logs/ablation2_analysis.log 2>&1
  if grep -q "all done" data/logs/ablation2_driver.log 2>/dev/null; then
    break
  fi
done
echo "[watch] done $(date -Is)" >> data/logs/ablation2_analysis.log
