#!/usr/bin/env bash
# HTTP liveness check for DDOT GTFS-Realtime public endpoints.
# Proves more than TCP/HTTP: requires 2xx, protobuf Content-Type, and a non-empty body.
# A degraded endpoint that returns HTML or an empty 200 must FAIL.
set -euo pipefail

ENDPOINTS=(
  "https://www.myddotbus.com/gtfsrt/vehicles"
  "https://www.myddotbus.com/gtfsrt/trips"
  "https://www.myddotbus.com/gtfsrt/alerts"
)

failed=0
for url in "${ENDPOINTS[@]}"; do
  body="$(mktemp)"
  hdrs="$(mktemp)"
  # curl non-zero (DNS/timeout) → empty code; still treat as failure below.
  code="$(curl -sS -L -D "$hdrs" -o "$body" -w '%{http_code}' \
    --connect-timeout 10 --max-time 30 "$url" || true)"
  ctype="$(
    awk -F': ' 'BEGIN{IGNORECASE=1} tolower($1)=="content-type" {print tolower($2); exit}' "$hdrs" \
      | tr -d '\r'
  )"
  bytes="$(wc -c <"$body" | tr -d ' ')"
  rm -f "$body" "$hdrs"

  if [[ "$code" =~ ^2 ]] \
    && [[ "$ctype" == *protobuf* ]] \
    && [[ "${bytes:-0}" -gt 0 ]]; then
    echo "PASS: $url (HTTP $code, content-type=${ctype}, bytes=${bytes})"
  else
    echo "FAIL: $url (HTTP ${code:-unreachable}, content-type=${ctype:-none}, bytes=${bytes:-0})"
    failed=1
  fi
done

if [[ $failed -ne 0 ]]; then
  echo "FAIL: one or more DDOT GTFS-RT feeds are not live protobuf payloads"
  exit 1
fi
echo "PASS: DDOT GTFS-RT feeds live"
