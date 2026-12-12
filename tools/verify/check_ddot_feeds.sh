#!/usr/bin/env bash
# HTTP liveness check for DDOT GTFS-Realtime public endpoints.
set -euo pipefail

ENDPOINTS=(
  "https://www.myddotbus.com/gtfsrt/vehicles"
  "https://www.myddotbus.com/gtfsrt/trips"
  "https://www.myddotbus.com/gtfsrt/alerts"
)

failed=0
for url in "${ENDPOINTS[@]}"; do
  code="$(curl -sS -L -o /dev/null -w '%{http_code}' --connect-timeout 10 --max-time 30 "$url" || true)"
  if [[ "$code" =~ ^2 ]]; then
    echo "PASS: $url (HTTP $code)"
  else
    echo "FAIL: $url (HTTP ${code:-unreachable})"
    failed=1
  fi
done

if [[ $failed -ne 0 ]]; then
  echo "FAIL: one or more DDOT GTFS-RT feeds are not live"
  exit 1
fi
echo "PASS: DDOT GTFS-RT feeds live"
