#!/usr/bin/env bash
# Wait for the top-1/top-3 injection driver, then run the remaining arms
# sequentially on the bridge:
#   1. fresh top-1 replication block (empty + top-1, seeds 213-220)
#   2. strong skill-header arm
#   3. --base-guard adherence arm
#   4. leave-one-stage-out gate calibration (timmie)
set -u
cd "$(dirname "$0")/.."
while ! grep -q "inject all done" data/logs/injection_driver.log 2>/dev/null; do
  sleep 60
done
echo "=== injection done, starting round 2 $(date -Is) ==="
bash scripts/run_top1_replication.sh
bash scripts/run_strong_header.sh
bash scripts/run_base_guard.sh
bash scripts/run_gate_calibration.sh
echo "=== round 2 all done $(date -Is) ==="
