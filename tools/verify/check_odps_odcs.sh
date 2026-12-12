#!/usr/bin/env bash
# Validate ODPS / ODCS YAML against Bitol published JSON Schemas.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if ! python3 -c "import yaml, jsonschema" 2>/dev/null; then
  echo "Installing verify Python deps..."
  python3 -m pip install --user -q -r tools/verify/requirements.txt
fi

exec python3 tools/verify/check_odps_odcs.py
