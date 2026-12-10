#!/usr/bin/env bash
# Round 3 (after stopping top-3 at its partial sample): the top-1 replication
# is the priority, then the Q3 gate calibration, then the two secondary Q2 arms.
set -u
cd "$(dirname "$0")/.."
echo "=== round 3 start $(date -Is) ==="
bash scripts/run_top1_replication.sh
bash scripts/run_gate_calibration.sh
bash scripts/run_strong_header.sh
bash scripts/run_base_guard.sh
echo "=== round 3 all done $(date -Is) ==="
