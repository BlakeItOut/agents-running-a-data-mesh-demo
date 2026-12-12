#!/usr/bin/env python3
"""Consume a Kafka topic and assert a non-zero message count.

Logs **counts only** — never message keys, values, or credentials.
Intended for the ingest-pollers GitHub Actions verification step.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import uuid


def _env(name: str) -> str | None:
    value = os.environ.get(name)
    if value is None or value == "":
        return None
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--topic",
        default=_env("VERIFY_TOPIC") or "detroit.transit.raw.vehicle_positions",
        help="Topic to consume (default: detroit.transit.raw.vehicle_positions)",
    )
    parser.add_argument(
        "--bootstrap",
        default=_env("KAFKA_BOOTSTRAP_SERVERS") or _env("BOOTSTRAP_SERVERS"),
        help="Bootstrap servers (env KAFKA_BOOTSTRAP_SERVERS)",
    )
    parser.add_argument(
        "--api-key",
        default=_env("KAFKA_API_KEY"),
        help="Confluent Cloud API key (env KAFKA_API_KEY)",
    )
    parser.add_argument(
        "--api-secret",
        default=_env("KAFKA_API_SECRET"),
        help="Confluent Cloud API secret (env KAFKA_API_SECRET)",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=float(_env("VERIFY_TIMEOUT_SECONDS") or "45"),
        help="Max seconds to poll before evaluating the count",
    )
    parser.add_argument(
        "--min-messages",
        type=int,
        default=int(_env("VERIFY_MIN_MESSAGES") or "1"),
        help="Minimum message count required to pass (default: 1)",
    )
    parser.add_argument(
        "--group-id",
        default=_env("VERIFY_GROUP_ID"),
        help="Consumer group id (default: unique per run)",
    )
    args = parser.parse_args(argv)

    if not args.bootstrap:
        print("error: --bootstrap / KAFKA_BOOTSTRAP_SERVERS required", file=sys.stderr)
        return 2
    if not args.api_key or not args.api_secret:
        print("error: KAFKA_API_KEY and KAFKA_API_SECRET required", file=sys.stderr)
        return 2
    if args.min_messages < 1:
        print("error: --min-messages must be >= 1", file=sys.stderr)
        return 2

    try:
        from confluent_kafka import Consumer, KafkaError, KafkaException
    except ImportError as exc:
        print(f"error: confluent-kafka required: {exc}", file=sys.stderr)
        return 2

    group_id = args.group_id or f"verify-raw-count-{uuid.uuid4().hex[:12]}"
    conf = {
        "bootstrap.servers": args.bootstrap,
        "security.protocol": "SASL_SSL",
        "sasl.mechanisms": "PLAIN",
        "sasl.username": args.api_key,
        "sasl.password": args.api_secret,
        "group.id": group_id,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
        "client.id": "verify-topic-message-count",
    }

    consumer = Consumer(conf)
    count = 0
    watermark_total = 0
    deadline = time.monotonic() + max(args.timeout_seconds, 1.0)
    print(
        f"verify_start topic={args.topic} min_messages={args.min_messages} "
        f"timeout_seconds={args.timeout_seconds}",
        flush=True,
    )
    try:
        consumer.subscribe([args.topic])
        while time.monotonic() < deadline:
            msg = consumer.poll(1.0)
            parts = consumer.assignment()
            if parts and watermark_total == 0:
                # Sum high-low watermarks once assigned — count-only, no payloads.
                total = 0
                for tp in parts:
                    try:
                        low, high = consumer.get_watermark_offsets(tp, timeout=5.0)
                        total += max(0, high - low)
                    except Exception:
                        continue
                if total > 0:
                    watermark_total = total
                    print(
                        f"verify_watermarks topic={args.topic} "
                        f"retained_messages={watermark_total} "
                        f"partitions={len(parts)}",
                        flush=True,
                    )
            if msg is None:
                continue
            if msg.error():
                err = msg.error()
                if err.code() == KafkaError._PARTITION_EOF:  # noqa: SLF001
                    continue
                raise KafkaException(err)
            count += 1
            if count >= args.min_messages and watermark_total > 0:
                break
            if count >= args.min_messages and time.monotonic() > deadline - 1:
                break
    finally:
        try:
            consumer.close()
        except Exception:
            pass

    # Prefer watermark total for the logged count when available; always log both.
    reported = watermark_total if watermark_total > 0 else count
    print(
        f"verify_count topic={args.topic} polled={count} "
        f"retained_messages={reported}",
        flush=True,
    )
    if count < args.min_messages and reported < args.min_messages:
        print(
            f"verify_fail topic={args.topic} polled={count} "
            f"retained_messages={reported} min_messages={args.min_messages}",
            flush=True,
        )
        return 1
    print(
        f"verify_pass topic={args.topic} polled={count} "
        f"retained_messages={reported} min_messages={args.min_messages}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
