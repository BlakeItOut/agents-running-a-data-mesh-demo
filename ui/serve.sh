#!/usr/bin/env bash
# One-command local server for the Detroit Opportunity Scan.
# Live snapshot: http://127.0.0.1:${PORT:-8080}/api/snapshot
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PORT="${PORT:-8080}"
if ! python3 -c "import google.transit.gtfs_realtime_pb2" >/dev/null 2>&1; then
  echo "Installing ui/requirements.txt (gtfs-realtime-bindings)..."
  python3 -m pip install -r ui/requirements.txt
fi
exec python3 ui/serve.py "$PORT"
