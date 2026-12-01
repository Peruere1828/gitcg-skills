#!/usr/bin/env bash
# Project-local Qoder setup: offline npm install + copy the PAT.
#
# The PAT is copied from the research area (never printed) into
# .secrets/qoder_pat (0600, gitignored). npm packages stay under tools/qoder/
# and are never installed globally.
#
# Usage:
#   bash scripts/qoder_setup.sh
#   QODER_KEY_SRC=/path/to/key.txt bash scripts/qoder_setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=$(pwd)
KEY_SRC=${QODER_KEY_SRC:-/home/ubuntuaaa/projects/tmp/key.txt}

if [[ ! -f "$KEY_SRC" ]]; then
  echo "[qoder-setup] key not found: $KEY_SRC" >&2
  exit 1
fi

install -d -m 700 "$REPO/.secrets"
install -m 600 "$KEY_SRC" "$REPO/.secrets/qoder_pat"
echo "[qoder-setup] PAT copied to .secrets/qoder_pat (0600, gitignored)"

if [[ ! -f tools/qoder/package-lock.json ]]; then
  echo "[qoder-setup] tools/qoder/package-lock.json missing" >&2
  exit 1
fi
(
  cd tools/qoder
  QODER_SKIP_DOWNLOAD=1 npm ci --offline --no-audit --no-fund
)
node tools/qoder/node_modules/.bin/qoderclicn --version
echo "[qoder-setup] npm packages installed locally under tools/qoder/node_modules"
