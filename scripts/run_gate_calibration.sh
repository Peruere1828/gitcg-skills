#!/usr/bin/env bash
# Q3 process/gate calibration: leave-one-stage-out on timmie.
# Base = v6 with the two timmie stage-specific skills removed (only the three
# pinned strategies remain). Candidate = full v6.  If the full library beats the
# ablated one on 50 paired seeds, a whole-stage skill set has a detectable
# effect and the 50-seed package gate is not structurally blind.  If not, the
# main timmie +6 was noise (or the skills are not the cause).
set -u
cd "$(dirname "$0")/.."
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
SEEDS=${SEEDS:-$(seq -s, 221 270)}
mkdir -p data/gate/ablation_timmie data/logs
echo "=== gate calibration start $(date -Is) ==="
"$PY" -m scripts.package_gate \
  --base-lib data/skills/dyn_v6_no_timmie \
  --candidate-lib data/skills/dyn_v4 \
  --stage timmie --seeds "$SEEDS" \
  --loadout reports/loadouts/v4 --workers 8 \
  --out data/gate/ablation_timmie --tag timmie_skills \
  > data/logs/gate_calibration.log 2>&1
echo "=== gate calibration exit=$? $(date -Is) ==="
