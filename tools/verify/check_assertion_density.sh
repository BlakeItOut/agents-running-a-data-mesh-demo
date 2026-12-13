#!/usr/bin/env bash
# NASA Power-of-10 assertion-density sensor (producers, pollers, dispatcher, gardeners).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

python3 tools/verify/test_assertion_density.py
exec python3 tools/verify/check_assertion_density.py
