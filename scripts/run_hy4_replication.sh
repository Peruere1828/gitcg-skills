#!/usr/bin/env bash
# Replicate the Qoder-era ablation conclusions with the OpenCode Go model
# ``hy4-flash`` (provider opencode_go; NOT Qoder).
#
# Usage:
#   bash scripts/run_hy4_replication.sh
#   ARMS="probe_with_none,empty,curated" bash scripts/run_hy4_replication.sh
#   DRY_RUN=1 bash scripts/run_hy4_replication.sh
#
# Resume is automatic in skillloop.run (keyed by stage/seed + fingerprint);
# existing JSONL files are never deleted.  Any nonzero arm exit stops the script.
set -u
cd "$(dirname "$0")/.."

# OpenCode Go credentials/base_url come from the environment or .env; do NOT
# source scripts/qoder_env.sh (that points at the Qoder localhost bridge).
export PY=${PY:-/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python}
export OMP_NUM_THREADS=1
export GITCG_LLM_MODEL=hy4-flash
export GITCG_LLM_REASONING=${GITCG_LLM_REASONING:-none}
export GITCG_LLM_PROVIDER=opencode_go

STAGES=${STAGES:-blanche,buyun,chefmao,irontonguetian,lan,liusu,marjorie,shitou,timaeus,timmie,uncletian,wagner}
SEEDS=${SEEDS:-$(seq -s, 241 252)}
LOW_SEEDS=${LOW_SEEDS:-$(echo "$SEEDS" | cut -d, -f1-2)}
OUT=${OUT:-data/runs/hy4}
LOGDIR=${LOGDIR:-data/logs}
WORKERS=${WORKERS:-8}
DRY_RUN=${DRY_RUN:-0}
ARMS=${ARMS:-all}
BUDGET=${BUDGET:-10}

COMMON=(--stages "$STAGES" --stage-rules --stage-decks configs/stage_decks.json
        --model hy4-flash --workers "$WORKERS")

mkdir -p "$OUT" "$LOGDIR"

want () {
  [ "$ARMS" = "all" ] && return 0
  local a
  for a in $(printf '%s' "$ARMS" | tr ',' ' '); do
    [ "$a" = "$1" ] && return 0
  done
  return 1
}

# run <arm-name> <extra args...>  (appends --out "$OUT/<arm-name>.jsonl")
run () {
  local name="$1"; shift
  local log="$LOGDIR/hy4_${name}.log"
  if [ "$DRY_RUN" = "1" ]; then
    printf '[dry-run] %s: GITCG_LLM_BUDGET_USD=%s %q -m skillloop.run' \
      "$name" "$BUDGET" "$PY"
    printf ' %q' "$@" --out "$OUT/$name.jsonl"
    printf '\n'
    return 0
  fi
  echo "=== hy4/$name start $(date -Is) ===" | tee -a "$log"
  local rc=0
  GITCG_LLM_BUDGET_USD="$BUDGET" "$PY" -m skillloop.run "$@" --out "$OUT/$name.jsonl" \
    >>"$log" 2>&1 || rc=$?
  echo "=== hy4/$name exit=$rc $(date -Is) ===" | tee -a "$log"
  if [ "$rc" -ne 0 ]; then
    echo "ERROR: hy4/$name failed with exit=$rc; see $log" >&2
    exit "$rc"
  fi
  return 0
}

# probe <arm-name> <with|without> <none|low>
# stdout (the JSON report) goes to $OUT/probe_rules_<rules>_<reasoning>.json.
probe () {
  local name="$1" rules="$2" reasoning="$3"
  local out="$OUT/probe_rules_${rules}_${reasoning}.json"
  local log="$LOGDIR/hy4_${name}.log"
  if [ "$DRY_RUN" = "1" ]; then
    printf '[dry-run] %s: GITCG_LLM_BUDGET_USD=%s %q -m scripts.probe_rules --rules %s --reasoning %s --model hy4-flash > %s\n' \
      "$name" "$BUDGET" "$PY" "$rules" "$reasoning" "$out"
    return 0
  fi
  echo "=== hy4/$name start $(date -Is) ===" | tee -a "$log"
  local rc=0
  GITCG_LLM_BUDGET_USD="$BUDGET" "$PY" -m scripts.probe_rules \
    --rules "$rules" --reasoning "$reasoning" --model hy4-flash \
    >"$out" 2>>"$log" || rc=$?
  echo "=== hy4/$name exit=$rc $(date -Is) ===" | tee -a "$log"
  if [ "$rc" -ne 0 ]; then
    echo "ERROR: hy4/$name failed with exit=$rc; see $log" >&2
    exit "$rc"
  fi
  return 0
}

# 1) rule probes
if want probe_with_none; then
  probe probe_with_none with none
fi
if want probe_without_none; then
  probe probe_without_none without none
fi
if want probe_with_low; then
  probe probe_with_low with low
fi

# 2-13) full-seed arms
if want scripted; then
  run scripted --group scripted --seeds "$SEEDS" "${COMMON[@]}"
fi
if want empty; then
  run empty --group llm_empty --seeds "$SEEDS" "${COMMON[@]}"
fi
if want curated; then
  run curated --group dynamic --library data/skills/dyn_v4 \
    --loadout reports/loadouts/v4_ss_only --seeds "$SEEDS" "${COMMON[@]}"
fi
if want top5; then
  run top5 --group dynamic --library data/skills/dyn_v4 \
    --loadout reports/loadouts/v4 --seeds "$SEEDS" "${COMMON[@]}"
fi
if want static; then
  run static --group static --library data/skills/static_v1 \
    --loadout reports/loadouts/v2 --seeds "$SEEDS" "${COMMON[@]}"
fi
if want curated_placebo; then
  run curated_placebo --group dynamic --library data/skills/dyn_v6_placebo \
    --loadout reports/loadouts/v4_ss_only --seeds "$SEEDS" "${COMMON[@]}"
fi
if want random3_a; then
  run random3_a --group dynamic --library data/skills/dyn_v4 \
    --loadout reports/loadouts/random3_a --seeds "$SEEDS" "${COMMON[@]}"
fi
if want random3_b; then
  run random3_b --group dynamic --library data/skills/dyn_v4 \
    --loadout reports/loadouts/random3_b --seeds "$SEEDS" "${COMMON[@]}"
fi
if want all40; then
  run all40 --group dynamic --library data/skills/dyn_v4 \
    --loadout reports/loadouts/all40 --seeds "$SEEDS" "${COMMON[@]}"
fi
if want round_plan; then
  run round_plan --group dynamic --library data/skills/dyn_v4 \
    --loadout reports/loadouts/v4_ss_only --seeds "$SEEDS" \
    "${COMMON[@]}" --round-plan
fi
if want plan_low; then
  run plan_low --group dynamic --library data/skills/dyn_v4 \
    --loadout reports/loadouts/v4_ss_only --seeds "$SEEDS" \
    "${COMMON[@]}" --plan-effort low
fi
if want plan_low_empty; then
  run plan_low_empty --group llm_empty --seeds "$SEEDS" \
    "${COMMON[@]}" --plan-effort low
fi

# 14-15) expensive reasoning=low arms (LOW_SEEDS only)
if want low; then
  run low --group dynamic --library data/skills/dyn_v4 \
    --loadout reports/loadouts/v4_ss_only --seeds "$LOW_SEEDS" \
    "${COMMON[@]}" --reasoning low
fi
if want low_empty; then
  run low_empty --group llm_empty --seeds "$LOW_SEEDS" \
    "${COMMON[@]}" --reasoning low
fi

echo "=== hy4 all done $(date -Is) ==="
