#!/usr/bin/env python3
"""Emit one ops-backbone event (file always; Kafka when credentials present).

Stdlib-only for GitHub Actions. Optional Kafka via confluent-kafka when
KAFKA_BOOTSTRAP_ENDPOINT + KAFKA_API_KEY + KAFKA_API_SECRET are set.

Examples:
  python3 tools/ops_events/emit.py \\
    --type github.gate.passed --repo BlakeItOut/agents-running-a-data-mesh-demo \\
    --actor github-actions[bot] --pr 42 --payload '{"run_url":"https://…"}'

  # Self-report Grok Build usage at end of a cycle:
  python3 tools/ops_events/emit.py \\
    --type billing.grokbuild.usage_snapshot --repo owner/repo --actor agent \\
    --payload '{"tokens_in":1000,"tokens_out":200,"model":"composer-2","est_cost_usd":0.05}'
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".github" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import ops_events as oe  # noqa: E402


def _maybe_publish_kafka(event: dict) -> str:
    """Best-effort produce to detroit.transit.ops.events. Returns status string."""
    assert isinstance(event, dict) and event.get("event_id"), "event must carry event_id"
    assert isinstance(event.get("type"), str) and event.get("type"), "event type must be a non-empty string"
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP_ENDPOINT", "").strip()
    api_key = os.environ.get("KAFKA_API_KEY", "").strip()
    api_secret = os.environ.get("KAFKA_API_SECRET", "").strip()
    if not (bootstrap and api_key and api_secret):
        return "skipped-no-kafka-creds"
    try:
        from confluent_kafka import Producer  # type: ignore
    except ImportError:
        return "skipped-no-confluent-kafka"

    topic = os.environ.get("OPS_EVENTS_TOPIC", oe.OPS_TOPIC).strip() or oe.OPS_TOPIC
    conf = {
        "bootstrap.servers": bootstrap.replace("SASL_SSL://", ""),
        "security.protocol": "SASL_SSL",
        "sasl.mechanisms": "PLAIN",
        "sasl.username": api_key,
        "sasl.password": api_secret,
    }
    producer = Producer(conf)
    key = event["event_id"].encode("utf-8")
    value = oe.event_json_line(event).encode("utf-8")
    err_holder: list[str] = []

    def _cb(err, _msg):  # noqa: ANN001
        assert isinstance(err_holder, list), "delivery errors accumulate in a list"
        assert isinstance(topic, str) and topic, "publish topic must be a non-empty string"
        if err is not None:
            err_holder.append(str(err))

    producer.produce(topic=topic, key=key, value=value, on_delivery=_cb)
    producer.flush(30)
    if err_holder:
        return f"kafka-error:{err_holder[0]}"
    return f"kafka-ok:{topic}"


def main(argv: list[str] | None = None) -> int:
    assert argv is None or isinstance(argv, list), "argv must be a list when provided"
    assert oe.OPS_TOPIC.startswith("detroit.transit."), "ops topic must stay on the detroit transit prefix"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--type", required=True, help="Namespaced event type")
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--actor", required=True, help="Actor login or system id")
    parser.add_argument("--pr", type=int, default=None, help="Optional PR number")
    parser.add_argument("--event-id", default=None, help="Optional idempotency key")
    parser.add_argument("--source", default="tools.ops_events.emit")
    parser.add_argument(
        "--payload",
        default="{}",
        help="JSON object string for the payload",
    )
    parser.add_argument(
        "--log-file",
        default="artifacts/ops-events/ops-events.jsonl",
        help="JSON Lines path to append",
    )
    parser.add_argument(
        "--no-kafka",
        action="store_true",
        help="Force file-only even if Kafka env is set",
    )
    args = parser.parse_args(argv)

    try:
        payload = json.loads(args.payload)
    except json.JSONDecodeError as exc:
        print(f"FAIL: invalid --payload JSON: {exc}", file=sys.stderr)
        return 2
    if not isinstance(payload, dict):
        print("FAIL: --payload must be a JSON object", file=sys.stderr)
        return 2

    try:
        event = oe.make_event(
            args.type,
            repo=args.repo,
            actor=args.actor,
            pr_number=args.pr,
            payload=payload,
            event_id=args.event_id,
            source=args.source,
        )
    except ValueError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2

    log_path = Path(args.log_file)
    oe.append_event_jsonl(log_path, event)
    print(f"PASS: appended {event['type']} → {log_path}")
    print(oe.event_json_line(event))

    if args.no_kafka:
        print("NOTICE: --no-kafka; file-only emit")
    else:
        status = _maybe_publish_kafka(event)
        print(f"NOTICE: kafka={status}")

    # Emitters must not fail caller workflows for Kafka/file side effects alone
    # when the envelope was written — exit 0 after successful file append.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
