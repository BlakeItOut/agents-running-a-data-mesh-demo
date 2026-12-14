#!/usr/bin/env bash
# Staged Confluent teardown: redacted destroy set, cost draft, and the plan-before-apply gate.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

python3 -m unittest discover -s tools/teardown -v
echo "PASS: teardown stage"
