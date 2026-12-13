#!/usr/bin/env bash
# Domain lint for ODPS / ODCS manifests (topic owner, field type, PII class, product name).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if ! python3 -c "import yaml" 2>/dev/null; then
  echo "Installing verify Python deps..."
  python3 -m pip install --user -q -r tools/verify/requirements.txt
fi

python3 tools/verify/test_contract_lint.py
exec python3 tools/verify/check_contract_lint.py
