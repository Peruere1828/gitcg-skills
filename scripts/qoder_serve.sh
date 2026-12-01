#!/usr/bin/env bash
# Start/stop the project-local Qoder bridges.
#
#   bash scripts/qoder_serve.sh start     # SDK bridge on 127.0.0.1:8791 (in-game/extraction)
#   bash scripts/qoder_serve.sh start-cli # official CLI bridge on 127.0.0.1:8792
#   bash scripts/qoder_serve.sh status
#   bash scripts/qoder_serve.sh stop
#
# Both bridges are single-user, 127.0.0.1-only and never relay Qoder's service.
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=$(pwd)
PORT=${QODER_BRIDGE_PORT:-8791}
CLI_PORT=${QODER_CLI_PORT:-8792}
PID_DIR="$REPO/data/qoder"
LOG_DIR="$REPO/data/qoder"
mkdir -p "$PID_DIR" "$LOG_DIR"

health() {
  curl -sf -m 2 "http://127.0.0.1:${1}/health"
}

wait_health() {
  local port=$1 name=$2
  for _ in $(seq 1 40); do
    if health "$port" >/dev/null 2>&1; then
      echo "[qoder-serve] $name ready: $(health "$port")"
      return 0
    fi
    sleep 1
  done
  echo "[qoder-serve] $name failed to become healthy (port $port)" >&2
  return 1
}

start_sdk() {
  if [[ ! -f .secrets/qoder_pat ]]; then
    echo "[qoder-serve] missing .secrets/qoder_pat; run scripts/qoder_setup.sh" >&2
    exit 1
  fi
  if health "$PORT" >/dev/null 2>&1; then
    echo "[qoder-serve] SDK bridge already up: $(health "$PORT")"
    return 0
  fi
  setsid node tools/qoder/bridge.mjs \
    --port "$PORT" \
    --concurrency "${QODER_BRIDGE_CONCURRENCY:-8}" \
    --effort "${QODER_BRIDGE_EFFORT:-none}" \
    --timeout "${QODER_BRIDGE_TIMEOUT_MS:-600000}" \
    > "$LOG_DIR/bridge.log" 2>&1 < /dev/null &
  echo $! > "$PID_DIR/bridge.pid"
  wait_health "$PORT" sdk
}

start_cli() {
  if [[ ! -f .secrets/qoder_pat ]]; then
    echo "[qoder-serve] missing .secrets/qoder_pat; run scripts/qoder_setup.sh" >&2
    exit 1
  fi
  if health "$CLI_PORT" >/dev/null 2>&1; then
    echo "[qoder-serve] CLI bridge already up: $(health "$CLI_PORT")"
    return 0
  fi
  setsid node tools/qoder/cli-bridge.mjs \
    --port "$CLI_PORT" \
    --concurrency "${QODER_CLI_CONCURRENCY:-8}" \
    > "$LOG_DIR/cli-bridge.log" 2>&1 < /dev/null &
  echo $! > "$PID_DIR/cli-bridge.pid"
  wait_health "$CLI_PORT" cli
}

stop_one() {
  local pid_file=$1 name=$2
  if [[ -f "$pid_file" ]]; then
    local pid
    pid=$(cat "$pid_file")
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      echo "[qoder-serve] stopped $name (pid $pid)"
    fi
    rm -f "$pid_file"
  fi
}

case "${1:-status}" in
  start) start_sdk ;;
  start-cli) start_cli ;;
  restart) stop_one "$PID_DIR/bridge.pid" sdk; sleep 1; start_sdk ;;
  stop) stop_one "$PID_DIR/bridge.pid" sdk; stop_one "$PID_DIR/cli-bridge.pid" cli ;;
  status)
    echo -n "sdk: "; health "$PORT" || echo "down"
    echo
    echo -n "cli: "; health "$CLI_PORT" || echo "down"
    echo
    ;;
  *) echo "usage: $0 {start|start-cli|stop|restart|status}" >&2; exit 2 ;;
esac
