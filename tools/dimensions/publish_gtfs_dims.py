#!/usr/bin/env python3
"""Publish GTFS route/stop dimension snapshots to Kafka compacted topics.

Reads data/dimensions/gtfs_routes.json and gtfs_stops.json (from
load_gtfs_static.py) and produces JSON records to:

  detroit.transit.dim.gtfs_routes
  detroit.transit.dim.gtfs_stops

Requires confluent-kafka and the same cluster credentials as the DDOT poller.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROUTES = REPO_ROOT / "data" / "dimensions" / "gtfs_routes.json"
DEFAULT_STOPS = REPO_ROOT / "data" / "dimensions" / "gtfs_stops.json"

TOPIC_ROUTES = "detroit.transit.dim.gtfs_routes"
TOPIC_STOPS = "detroit.transit.dim.gtfs_stops"
MAX_DIM_RECORDS = 100_000


def _load_records(path: Path) -> list[dict[str, Any]]:
    assert isinstance(path, Path), "path must be a Path"
    envelope = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(envelope, dict), "dimension file must be a JSON object"
    records = envelope.get("records")
    if not isinstance(records, list):
        raise ValueError(f"{path}: missing records[]")
    assert len(records) <= MAX_DIM_RECORDS, "dimension snapshot exceeds the publish bound"
    return records


def _build_producer(bootstrap: str, api_key: str | None, api_secret: str | None):
    assert isinstance(bootstrap, str) and bootstrap.strip(), "bootstrap servers are required"
    assert api_key is None or isinstance(api_key, str), "api key must be a string when set"
    try:
        from confluent_kafka import Producer  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "confluent-kafka is required. Install ingest/ddot_gtfsrt/requirements.txt"
        ) from exc

    conf: dict[str, Any] = {
        "bootstrap.servers": bootstrap,
        "client.id": "gtfs-dim-publisher",
        "acks": "all",
        "linger.ms": 20,
        "compression.type": "lz4",
    }
    if api_key and api_secret:
        conf.update(
            {
                "security.protocol": "SASL_SSL",
                "sasl.mechanisms": "PLAIN",
                "sasl.username": api_key,
                "sasl.password": api_secret,
            }
        )
    elif api_key or api_secret:
        raise SystemExit("Both KAFKA_API_KEY and KAFKA_API_SECRET are required together")
    return Producer(conf)


def _publish(producer: Any, topic: str, key_field: str, records: list[dict[str, Any]]) -> int:
    assert producer is not None and hasattr(producer, "produce"), "producer must expose produce"
    assert isinstance(topic, str) and topic and isinstance(key_field, str) and key_field, (
        "topic and key field are required"
    )
    count = 0
    assert len(records) <= MAX_DIM_RECORDS, "publish batch exceeds the dimension bound"
    for rec in records:
        key = str(rec.get(key_field) or "")
        if not key:
            continue
        value = json.dumps(rec, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        producer.produce(topic=topic, key=key.encode("utf-8"), value=value)
        count += 1
        if count % 500 == 0:
            producer.poll(0)
    producer.flush(60)
    assert count <= MAX_DIM_RECORDS, "published count exceeded the dimension bound"
    return count


def main(argv: list[str] | None = None) -> int:
    assert argv is None or isinstance(argv, list), "argv must be a list when provided"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routes", type=Path, default=DEFAULT_ROUTES)
    parser.add_argument("--stops", type=Path, default=DEFAULT_STOPS)
    parser.add_argument(
        "--bootstrap",
        default=os.environ.get("KAFKA_BOOTSTRAP_SERVERS")
        or os.environ.get("BOOTSTRAP_SERVERS"),
    )
    parser.add_argument("--api-key", default=os.environ.get("KAFKA_API_KEY"))
    parser.add_argument("--api-secret", default=os.environ.get("KAFKA_API_SECRET"))
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print counts only; do not connect to Kafka",
    )
    args = parser.parse_args(argv)
    assert args.routes is not None and args.stops is not None, "route and stop paths are required"

    routes = _load_records(args.routes)
    stops = _load_records(args.stops)
    print(f"routes={len(routes)} stops={len(stops)}", file=sys.stderr)

    if args.dry_run:
        print(f"dry-run: would publish to {TOPIC_ROUTES} and {TOPIC_STOPS}")
        return 0

    if not args.bootstrap:
        print(
            "ERROR: --bootstrap or KAFKA_BOOTSTRAP_SERVERS / BOOTSTRAP_SERVERS required",
            file=sys.stderr,
        )
        return 1

    producer = _build_producer(args.bootstrap, args.api_key, args.api_secret)
    n_routes = _publish(producer, TOPIC_ROUTES, "route_id", routes)
    n_stops = _publish(producer, TOPIC_STOPS, "stop_id", stops)
    print(f"published routes={n_routes} topic={TOPIC_ROUTES}")
    print(f"published stops={n_stops} topic={TOPIC_STOPS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
