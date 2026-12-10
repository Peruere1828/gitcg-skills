#!/usr/bin/env bash
# Wait for the top-1/top-3 injection driver, then run the remaining Q2/Q3 arms
# sequentially on the bridge: strong header, base-guard, gate calibration.
set -u
cd "$(dirname "$0")/.."
while ! grep -q "inject all done" data/logs/injection_driver.log 2>/dev/null; do
  sleep 60
done
echo "=== injection done, starting round 2 $(date -Is) ==="
bash scripts/run_strong_header.sh
bash scripts/run_base_guard.sh
bash scripts/run_gate_calibration.sh
echo "=== round 2 all done $(date -Is) ==="
