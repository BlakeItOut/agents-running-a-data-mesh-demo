#!/usr/bin/env bash
# Read-back for a Lightning Table (RTCE topic). Exit 0 only when the live
# resource shows the expected topic and phase ACTIVE.
# Flink statement list is not this check.
set -euo pipefail

TOPIC="detroit.transit.enriched.vehicle_positions"
ENV_ID="${LIGHTNING_ENV_ID:-env-n9y8kv}"
CLUSTER_ID="${LIGHTNING_CLUSTER_ID:-lkc-81owqp7}"
OUT_DIR="artifacts/verify-confluent/lightning-tables"

usage() {
  echo "Usage: $0 [--topic NAME] [--environment ENV] [--cluster LKC] [--out DIR]" >&2
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --topic) TOPIC="$2"; shift 2 ;;
    --environment) ENV_ID="$2"; shift 2 ;;
    --cluster) CLUSTER_ID="$2"; shift 2 ;;
    --out) OUT_DIR="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 1 ;;
  esac
done

mkdir -p "$OUT_DIR"
DESCRIBE_JSON="${OUT_DIR}/describe.json"
COMMAND="confluent rtce rtce-topic describe"

# Do not pass -v; traces can include secrets.
if command -v confluent >/dev/null 2>&1 \
  && confluent rtce rtce-topic describe "$TOPIC" \
    --environment "$ENV_ID" \
    --cluster "$CLUSTER_ID" \
    -o json >"$DESCRIBE_JSON" 2>"${OUT_DIR}/cli.err"; then
  echo "Read-back via Confluent CLI"
else
  # CLI v4 requires an email login. CI holds a Cloud API key, which is the
  # credential for the same RTCE GET the describe command calls.
  echo "CLI describe has no Cloud login; reading the RTCE API" >&2
  COMMAND="GET /rtce/v1/rtce-topics"
  python3 - "$DESCRIBE_JSON" "$TOPIC" "$ENV_ID" "$CLUSTER_ID" <<'PY'
import base64, json, os, sys, urllib.error, urllib.parse, urllib.request

out_path, topic, env_id, cluster_id = sys.argv[1:]
key = os.environ.get("CONFLUENT_CLOUD_API_KEY", "")
secret = os.environ.get("CONFLUENT_CLOUD_API_SECRET", "")
if not key or not secret:
    print("FAIL: CLI is not logged in and CONFLUENT_CLOUD_API_KEY is unset", file=sys.stderr)
    sys.exit(1)
query = urllib.parse.urlencode({"environment": env_id, "spec.kafka_cluster": cluster_id})
topic_q = urllib.parse.quote(topic, safe="")
url = f"https://api.confluent.cloud/rtce/v1/rtce-topics/{topic_q}?{query}"
token = base64.b64encode(f"{key}:{secret}".encode()).decode()
req = urllib.request.Request(url, headers={"Authorization": f"Basic {token}"})
try:
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read()
        status = resp.status
except urllib.error.HTTPError as err:
    detail = err.read().decode("utf-8", "replace")[:500]
    print(f"FAIL: RTCE GET HTTP {err.code}: {detail}", file=sys.stderr)
    sys.exit(1)
if status != 200:
    print(f"FAIL: RTCE GET HTTP {status}", file=sys.stderr)
    sys.exit(1)
with open(out_path, "wb") as fh:
    fh.write(body)
print("Wrote RTCE describe JSON")
PY
fi

python3 - "$DESCRIBE_JSON" "$OUT_DIR/proof.json" "$TOPIC" "$ENV_ID" "$CLUSTER_ID" "$COMMAND" <<'PY'
import json, sys
from datetime import datetime, timezone

describe_path, proof_path, expect_topic, env_id, cluster_id, command = sys.argv[1:]
raw = json.load(open(describe_path))

def dig(obj, *keys):
    cur = obj
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur

phase = dig(raw, "status", "phase")
topic = dig(raw, "spec", "topic_name")
if phase is None and isinstance(raw, dict):
    phase = raw.get("phase")
if topic is None and isinstance(raw, dict):
    topic = raw.get("topic_name")

error_message = dig(raw, "status", "error_message") or ""
proof = {
    "topic_name": topic,
    "phase": phase,
    "environment": env_id,
    "cluster": cluster_id,
    "error_message": error_message or None,
    "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "command": command,
}
with open(proof_path, "w", encoding="utf-8") as fh:
    json.dump(proof, fh, indent=2)
    fh.write("\n")
print(f"topic={topic} phase={phase}")
if topic != expect_topic:
    print(f"FAIL: topic_name {topic!r} != {expect_topic!r}", file=sys.stderr)
    sys.exit(2)
if phase != "ACTIVE":
    detail = f" error_message={error_message}" if error_message else ""
    print(f"FAIL: phase {phase!r} is not ACTIVE.{detail}", file=sys.stderr)
    sys.exit(3)
print("PASS: Lightning Table ACTIVE on enriched topic")
PY
