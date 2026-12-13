#!/usr/bin/env bash
# Read-back for a Lightning Table (RTCE topic). Exit 0 only when describe shows
# the expected topic and phase ACTIVE. Flink statement list is not this check.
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

if ! command -v confluent >/dev/null 2>&1; then
  echo "FAIL: confluent CLI not on PATH" >&2
  exit 1
fi

mkdir -p "$OUT_DIR"
DESCRIBE_JSON="${OUT_DIR}/describe.json"

# --environment / --cluster select the Detroit cluster. Do not pass -v (traces can include secrets).
confluent rtce rtce-topic describe "$TOPIC" \
  --environment "$ENV_ID" \
  --cluster "$CLUSTER_ID" \
  -o json >"$DESCRIBE_JSON"

python3 - "$DESCRIBE_JSON" "$OUT_DIR/proof.json" "$TOPIC" "$ENV_ID" "$CLUSTER_ID" <<'PY'
import json, sys
from datetime import datetime, timezone

describe_path, proof_path, expect_topic, env_id, cluster_id = sys.argv[1:]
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
    "command": "confluent rtce rtce-topic describe",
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
