#!/usr/bin/env python3
"""Publish the route-stop cell dimension to Kafka.

Reads the same DDOT static GTFS zip as load_gtfs_static.py (Mobility Database
mdb-464) and produces one compacted JSON record per cell from
route_stop_cells.build_cells.

Does not print API secrets. --dry-run prints counts and, with --score-feed,
how often the cell agrees with the exact nearest stop on the live vehicle feed.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "dimensions"))

from route_stop_cells import (  # noqa: E402
    CELL_TOPIC,
    SCALE,
    build_cells,
    cell_key,
    nearest_stop,
    stops_by_route,
)

MDB_LATEST_URL = (
    "https://storage.googleapis.com/storage/v1/b/mdb-latest/o/"
    "us-michigan-detroit-department-of-transportation-ddot-gtfs-464.zip?alt=media"
)
VEHICLES_URL = "https://www.myddotbus.com/gtfsrt/vehicles"
USER_AGENT = "agents-running-a-data-mesh-demo/route-stop-cells"


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def _csv(zf: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    member = next(
        info.filename
        for info in zf.infolist()
        if not info.is_dir() and Path(info.filename).name.lower() == name.lower()
    )
    return list(csv.DictReader(io.StringIO(zf.read(member).decode("utf-8-sig"))))


def load_cells(blob: bytes) -> tuple[list, dict, dict[str, str]]:
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        feed_info = _csv(zf, "feed_info.txt")
        trips = _csv(zf, "trips.txt")
        stop_times = _csv(zf, "stop_times.txt")
        stops = _csv(zf, "stops.txt")
        routes = {row["route_id"]: row for row in _csv(zf, "routes.txt") if row.get("route_id")}
    grouped = stops_by_route(trips, stop_times, stops)
    cells = build_cells(grouped, routes=routes)
    info = feed_info[0] if feed_info else {}
    return cells, grouped, info


def score_feed(cells: list, grouped: dict) -> dict[str, int]:
    from google.transit import gtfs_realtime_pb2

    index = {cell.key: cell for cell in cells}
    msg = gtfs_realtime_pb2.FeedMessage()
    msg.ParseFromString(_download(VEHICLES_URL))
    scored = agree = miss = no_route = 0
    for ent in msg.entity:
        if not ent.HasField("vehicle"):
            continue
        vp = ent.vehicle
        if not (vp.HasField("position") and vp.HasField("trip") and vp.trip.route_id):
            no_route += 1
            continue
        route_id = vp.trip.route_id
        lat = float(vp.position.latitude)
        lon = float(vp.position.longitude)
        exact = nearest_stop(route_id, lat, lon, grouped)
        cell = index.get(cell_key(route_id, lat, lon))
        scored += 1
        if cell is None or exact is None:
            miss += 1
        elif cell.stop_id == exact.stop_id:
            agree += 1
    return {
        "scored": scored,
        "agree": agree,
        "disagree": scored - agree - miss,
        "miss": miss,
        "no_route": no_route,
        "scale": SCALE,
        "cells": len(cells),
    }


def _admin_and_producer(bootstrap: str, api_key: str, api_secret: str):
    from confluent_kafka import Producer
    from confluent_kafka.admin import AdminClient

    conf = {
        "bootstrap.servers": bootstrap,
        "security.protocol": "SASL_SSL",
        "sasl.mechanisms": "PLAIN",
        "sasl.username": api_key,
        "sasl.password": api_secret,
    }
    return AdminClient(conf), Producer(
        {
            **conf,
            "client.id": "route-stop-cells",
            "acks": "all",
            "linger.ms": 50,
            "compression.type": "lz4",
            "queue.buffering.max.messages": 500000,
            "queue.buffering.max.kbytes": 262144,
        }
    )


def ensure_topic(admin, topic: str) -> None:
    from confluent_kafka.admin import NewTopic

    metadata = admin.list_topics(timeout=20)
    if topic in metadata.topics and metadata.topics[topic].error is None:
        print(f"topic exists {topic}")
        return
    new = NewTopic(
        topic,
        num_partitions=6,
        replication_factor=3,
        config={"cleanup.policy": "compact", "retention.ms": "-1", "segment.ms": "86400000"},
    )
    futures = admin.create_topics([new])
    futures[topic].result(60)
    print(f"created topic {topic}")


def publish(producer, topic: str, cells: list) -> int:
    count = 0
    for cell in cells:
        payload = json.dumps(cell.record(), separators=(",", ":")).encode("utf-8")
        while True:
            try:
                producer.produce(topic=topic, key=cell.key.encode("utf-8"), value=payload)
                break
            except BufferError:
                producer.poll(0.5)
        count += 1
        if count % 5000 == 0:
            producer.poll(0)
            print(f"queued {count}", file=sys.stderr)
    remaining = producer.flush(180)
    if remaining:
        raise SystemExit(f"producer flush left {remaining} messages")
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip-url", default=MDB_LATEST_URL)
    parser.add_argument("--topic", default=CELL_TOPIC)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--score-feed", action="store_true")
    parser.add_argument(
        "--bootstrap",
        default=os.environ.get("KAFKA_BOOTSTRAP_SERVERS") or os.environ.get("BOOTSTRAP_SERVERS"),
    )
    parser.add_argument("--api-key", default=os.environ.get("KAFKA_API_KEY"))
    parser.add_argument("--api-secret", default=os.environ.get("KAFKA_API_SECRET"))
    args = parser.parse_args(argv)

    blob = _download(args.zip_url)
    cells, grouped, info = load_cells(blob)
    print(
        f"feed_version={info.get('feed_version')} "
        f"feed_start={info.get('feed_start_date')} feed_end={info.get('feed_end_date')} "
        f"routes={len(grouped)} cells={len(cells)} scale={SCALE} topic={args.topic}"
    )
    if args.score_feed or args.dry_run:
        summary = score_feed(cells, grouped)
        print("score " + json.dumps(summary))
    if args.dry_run:
        return 0
    if not args.bootstrap or not args.api_key or not args.api_secret:
        print("ERROR: Kafka bootstrap and API key/secret are required", file=sys.stderr)
        return 1
    admin, producer = _admin_and_producer(args.bootstrap, args.api_key, args.api_secret)
    ensure_topic(admin, args.topic)
    n = publish(producer, args.topic, cells)
    print(f"published cells={n} topic={args.topic}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
