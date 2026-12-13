#!/usr/bin/env bash
# Validate container.yaml bindings and the generated conformance table.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

python3 tools/verify/check_container.py
