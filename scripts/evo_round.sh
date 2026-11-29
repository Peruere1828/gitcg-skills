#!/usr/bin/env bash
# One self-evolution round: train -> extract -> gate -> (accept: plan loadouts).
#
#   scripts/evo_round.sh 3 11,12,13,14,15 [6,7,8,9,10] [auto|stage,...]
#
# Protocol (PLAN D20 / EVAL_PROTOCOL §4.2):
#   * the gate always compares on the fixed evaluation block (default 6-10);
#   * the training block is new each round (11-15, 16-20, ...), so extraction sees
#     failures the current library has not already learned away;
#   * at most two games in flight (two concurrent LLM requests) everywhere;
#   * a rejected candidate is rolled back by the gate and the library stays current.
#
# Exit codes: 0 round finished, 1 extraction produced no candidates or the gate
# rejected the candidate (both are legitimate outcomes), 2 a run failed.
set -uo pipefail
cd "$(dirname "$0")/.."

ROUND=${1:?usage: evo_round.sh ROUND TRAIN_SEEDS [GATE_SEEDS] [ONLY_STAGES]}
TRAIN=${2:?missing training seeds}
GATE=${3:-6,7,8,9,10}
ONLY=${4:-}
NO_REPLACES=${NO_REPLACES:-0}
PY=${PY:-/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python}
export OMP_NUM_THREADS=1
LIB=data/skills/dyn_v4
LOADOUT=reports/loadouts/v4
TRAIN_OUT="data/runs/evo_r${ROUND}_train_s${TRAIN//,/-}.jsonl"
TRAIN_LOG="/tmp/opencode/evo_r${ROUND}_train.log"
EXTRACT_LOG="/tmp/opencode/evo_r${ROUND}_extract.log"
GATE_LOG="/tmp/opencode/evo_r${ROUND}_gate.log"
TRAIN_BUDGET=${TRAIN_BUDGET:-0.45}
GATE_BUDGET=${GATE_BUDGET:-0.80}

version() { "$PY" -c "import json;print(json.load(open('$LIB/library.json'))['library_version'])"; }

CUR=$(version)
echo "[evo] round $ROUND: base v$CUR, train seeds $TRAIN, gate seeds $GATE"

# 1) training evidence with the current library
GITCG_LLM_BUDGET_USD=$TRAIN_BUDGET setsid "$PY" -m skillloop.run \
  --group dynamic --stages all --seeds "$TRAIN" --workers 2 \
  --stage-rules --stage-decks configs/stage_decks.json \
  --library "$LIB" --loadout "$LOADOUT" --trace \
  --out "$TRAIN_OUT" > "$TRAIN_LOG" 2>&1 < /dev/null
TRAIN_RC=$?
if [ "$TRAIN_RC" -ne 0 ]; then
  echo "[evo] training run failed (exit $TRAIN_RC); see $TRAIN_LOG"; exit 2
fi
TRAIN_SPENT=$(grep -o '"spent_usd": [0-9.]*' "$TRAIN_LOG" | tail -1 | cut -d' ' -f2)
echo "[evo] trained: $(wc -l < "$TRAIN_OUT") games, \$$TRAIN_SPENT"

# 2) extract a candidate version (never reuses an existing history/vN.json).
#    ``auto`` restricts extraction to the stages that failed this training block,
#    so the candidate is a small package instead of ~18 mixed rewrites.
if [ "$ONLY" = "auto" ]; then
  ONLY=$("$PY" -c '
import collections, json, sys
rows = [json.loads(line) for line in open(sys.argv[1])]
per = collections.defaultdict(lambda: [0, 0])
for row in rows:
    bucket = per[row["stage"]]
    bucket[0] += bool(row["three_star"])
    bucket[1] += 1
weak = sorted((s for s, (w, n) in per.items() if w / n < 0.6),
              key=lambda s: (per[s][0] / per[s][1], s))
print(",".join(weak[:4]))
' "$TRAIN_OUT")
  echo "[evo] weak stages (3-star < 60%, max 4): ${ONLY:-none}"
fi
EXTRACT_ARGS=(--rows "$TRAIN_OUT" --base "$LIB" --out "$LIB")
if [ -n "$ONLY" ]; then
  EXTRACT_ARGS+=(--only-stages "$ONLY")
fi
if [ "$NO_REPLACES" = "1" ]; then
  EXTRACT_ARGS+=(--no-replaces)
fi
"$PY" -m scripts.extract_skills "${EXTRACT_ARGS[@]}" > "$EXTRACT_LOG" 2>&1
EXTRACT_RC=$?
if [ "$EXTRACT_RC" -ne 0 ]; then
  echo "[evo] extraction failed (exit $EXTRACT_RC); see $EXTRACT_LOG"; exit 2
fi
grep -E '^\[extract\] (replaced|wrote)' "$EXTRACT_LOG" | tail -4
EXTRACT_SPENT=$(grep -o '\$[0-9.]*' "$EXTRACT_LOG" | tail -1 | tr -d '$')
NEW=$(version)
if [ "$NEW" -eq "$CUR" ]; then
  echo "[evo] no candidate version was written (nothing to learn this round)"; exit 1
fi
echo "[evo] candidate v$NEW (base v$CUR), extraction \$$EXTRACT_SPENT"

# 3) gate the candidate against the admitted base on the fixed evaluation block
"$PY" -m scripts.skill_gate \
  --library "$LIB" --base-version "$CUR" --candidate-version "$NEW" \
  --seeds "$GATE" --workers 2 --budget "$GATE_BUDGET" \
  --out reports/gate --tag "dyn_v4_v${CUR}_vs_v${NEW}" \
  --rollback-on-reject > "$GATE_LOG" 2>&1
GATE_RC=$?
tail -5 "$GATE_LOG"

if [ "$GATE_RC" -eq 2 ]; then
  echo "[evo] gate run INVALID (endpoint/usage problem); see $GATE_LOG"; exit 2
fi

if [ "$GATE_RC" -eq 0 ]; then
  # accepted: freeze this version's loadouts for the next round's training run
  "$PY" -m scripts.plan_loadout --library "$LIB" --out "$LOADOUT" \
    --stages all --client real 2>&1 | tail -2
  echo "[evo] round $ROUND ACCEPTED: v$CUR -> v$NEW (current)"
else
  echo "[evo] round $ROUND REJECTED: stays v$CUR (candidate v$NEW kept in history/)"
fi

echo "[evo] round $ROUND spend: train \$$TRAIN_SPENT + extract \$$EXTRACT_SPENT + gate (see $GATE_LOG)"
exit 0
