#!/usr/bin/env bash
# Materialized-table spot checks. Fixture tests always run. The live query
# skips (exit 0) when Confluent Cloud credentials are absent.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

python3 tools/verify/test_materialized_spot.py
exec python3 tools/verify/check_materialized_spot.py
