#!/usr/bin/env bash
# Validate ODPS / ODCS YAML against pinned Bitol schemas, then maturity evidence.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if ! python3 -c "import yaml, jsonschema" 2>/dev/null; then
  echo "Installing verify Python deps..."
  python3 -m pip install --user -q -r tools/verify/requirements.txt
fi

set +e
python3 tools/verify/check_odps_odcs.py
schema_rc=$?
python3 .github/scripts/check_contracts.py
maturity_rc=$?
set -e

if [[ "$schema_rc" -ne 0 || "$maturity_rc" -ne 0 ]]; then
  exit 1
fi
