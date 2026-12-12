#!/usr/bin/env bash
# One-command local server for the Detroit Opportunity Scan UI scaffold.
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8080}"
echo "Detroit Opportunity Scan UI → http://127.0.0.1:${PORT}/"
echo "Mock data under ./data (source: mock). Ctrl+C to stop."
exec python3 -m http.server "$PORT" --bind 127.0.0.1
