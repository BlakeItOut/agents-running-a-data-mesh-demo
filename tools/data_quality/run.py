#!/usr/bin/env python3
"""Evaluate Detroit state assertions and publish their PR #76 ops events."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from celpy import Environment, celtypes, json_to_cel
from confluent_kafka import Consumer, KafkaException, Producer, TopicPartition
from fastavro import parse_schema, schemaless_reader

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / ".github/scripts"))
from ops_events import OPS_TOPIC, event_json_line, make_event  # noqa: E402

VEHICLES = "detroit.transit.enriched.vehicle_positions"
INSIGHTS = "detroit.transit.insights"
TOPICS = (VEHICLES, INSIGHTS)
GROUP = "detroit-transit-data-quality"
SOURCE = "kafka.cel.data-quality"
REPO = "BlakeItOut/agents-running-a-data-mesh-demo"
RULE_FILE = HERE / "rules.json"


class WireError(ValueError):
    """Unusable source value (not a CEL evaluation or infrastructure error)."""


def text(value):
    return value.strip() if isinstance(value, str) else ""


def number(value):
    if value is None:
        return None
    return float(value) if type(value) in (float, int) else float("inf")


def count(value):
    # A non-integral value is not a present count.
    return value if type(value) is int else None


def timestamp_ms(value, *, epoch_seconds=False):
    try:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, str):
            if epoch_seconds and value.isascii() and len(value) == 10 and value.isdigit():
                return int(value) * 1000
            dt = datetime.fromisoformat(value)
        else:
            return None
        return int((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp() * 1000)
    except (ValueError, OverflowError):
        return None


def normalize(topic, key, record):
    if topic == VEHICLES:
        fields = ("latitude", "longitude", "speed", "bearing", "stop_lat", "stop_lon")
        return {
            **{name: number(record.get(name)) for name in fields},
            **{name: text(record.get(name)) for name in ("vehicle_id", "stop_id", "stop_name")},
            "event_ms": timestamp_ms(record.get("event_ts")),
        }
    is_alert = key.startswith("alert|")
    start = timestamp_ms(record.get("window_start"), epoch_seconds=is_alert)
    return {
        **{name: text(record.get(name)) for name in ("kind", "signal", "agent_status", "summary", "route_id", "alert_header")},
        "key": key,
        "is_alert": is_alert,
        "start_ms": start,
        "event_ms": start if is_alert else timestamp_ms(record.get("window_end")),
        "vehicle_count": count(record.get("vehicle_count")),
        "stop_count": count(record.get("stop_count")),
        "avg_speed_mps": number(record.get("avg_speed_mps")),
    }


class Assertions:
    def __init__(self):
        catalog = RULE_FILE.read_bytes()
        self.digest = hashlib.sha256(catalog).hexdigest()
        env = Environment()
        self.rules = {
            topic: {rule: env.program(env.compile(expr)) for rule, expr in rules.items()}
            for topic, rules in json.loads(catalog).items()
        }
        self.writers = {
            int(path.stem.removeprefix("enriched-")): parse_schema(json.loads(path.read_text()))
            for path in HERE.glob("enriched-*.avsc")
        }

    def decode(self, topic, value):
        schema_id = int.from_bytes(value[1:5], "big") if len(value) >= 5 and value[0] == 0 else None
        try:
            if topic == VEHICLES:
                if schema_id not in self.writers:
                    raise WireError(f"unrecognized enriched Avro writer ID: {schema_id}")
                stream = io.BytesIO(value[5:])
                record = schemaless_reader(stream, self.writers[schema_id])
                if stream.read(1):
                    raise WireError("trailing bytes in enriched Avro value")
            else:
                record = json.loads(value[5:] if schema_id is not None else value)
            if not isinstance(record, dict):
                raise WireError("expected an object value")
            return record
        except WireError:
            raise
        except (ValueError, EOFError, IndexError, OverflowError) as exc:
            raise WireError(f"malformed {topic} value ({type(exc).__name__})") from exc

    def violations(self, topic, key, record, message_ms):
        p = normalize(topic, key, record)
        event_ms = p["event_ms"]
        # A missing clock is reported by its completeness rule, not as stale.
        lag = message_ms - event_ms if message_ms is not None and event_ms is not None else 0
        context = json_to_cel({"p": {name: value for name, value in p.items() if value is not None}, "lag_ms": lag})
        failed = []
        for rule, program in self.rules[topic].items():
            result = program.evaluate(context)
            if not isinstance(result, celtypes.BoolType):
                raise ValueError(f"{rule} must evaluate to a CEL boolean")
            if not result:
                failed.append(rule)
        if message_ms is None:
            failed.append("record.kafka_timestamp.required")
        return failed, event_ms

    def events(self, message):
        if message.value() is None:  # Kafka upsert tombstone
            return
        if any(name == "op" and value in (b"\x01", b"\x03") for name, value in (message.headers() or [])):
            return  # Flink before-image or deletion
        topic, partition, offset = message.topic(), message.partition(), message.offset()
        key = (message.key() or b"").decode("utf-8", errors="replace")
        _, message_ms = message.timestamp()
        message_ms = message_ms if message_ms is not None and message_ms >= 0 else None
        decode_error = None
        try:
            record = self.decode(topic, message.value())
            failed, event_ms = self.violations(topic, key, record, message_ms)
        except WireError as exc:
            decode_error = str(exc)
            failed, event_ms = ["record.wire.decodable"], None
        for rule in failed:
            freshness = rule.endswith(".freshness")
            future = freshness and message_ms < event_ms
            reason = decode_error or (
                "event_timestamp_in_future" if future else
                "event_timestamp_too_old" if freshness else rule
            )
            yield make_event(
                "dataquality.topic.freshness_breached" if freshness else "dataquality.contract.validation_failed",
                actor=GROUP, repo=REPO, source=SOURCE,
                event_id=f"{topic}:{partition}:{offset}:{rule}",
                payload={
                    "topic_name": topic, "partition": partition, "offset": offset, "record_key": key,
                    "message_timestamp_ms": message_ms, "event_timestamp_ms": event_ms,
                    "signal": rule, "reason": reason, "verdict": "fail",
                    "delivery": "push", "gardener": "feed" if freshness else "contract",
                    "freshness": "stale" if freshness and not future else "unknown",
                },
            )


def kafka_config():
    return {
        "bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"],
        "security.protocol": "SASL_SSL", "sasl.mechanisms": "PLAIN",
        "sasl.username": os.environ["KAFKA_API_KEY"], "sasl.password": os.environ["KAFKA_API_SECRET"],
    }


def assign_at_checkpoint(consumer, partitions):
    """Persist first-boot tail offsets even when the topics are temporarily quiet."""
    assigned = consumer.committed(partitions, timeout=10)
    initial = []
    for partition in assigned:
        if partition.error:
            raise KafkaException(partition.error)
        if partition.offset < 0:
            _, partition.offset = consumer.get_watermark_offsets(partition, timeout=5)
            initial.append(partition)
    consumer.assign(assigned)
    if initial:
        commit(consumer, initial)


def commit(consumer, offsets):
    for partition in consumer.commit(offsets=offsets, asynchronous=False):
        if partition.error:
            raise KafkaException(partition.error)


def publish(producer, events):
    failures = []

    def delivered(error, _):
        if error:
            failures.append(str(error))

    for event in events:
        producer.produce(
            OPS_TOPIC, key=event["event_id"], value=event_json_line(event), on_delivery=delivered,
        )
    pending = producer.flush(30) if events else 0
    if pending or failures:
        raise RuntimeError(f"ops publication failed before offset commit: {pending=}, {failures=}")


def run(assertions, config):
    client_id = f"{GROUP}-{assertions.digest[:12]}"
    consumer = Consumer({
        **config, "group.id": GROUP, "client.id": client_id, "auto.offset.reset": "latest",
        "enable.auto.commit": False, "enable.auto.offset.store": False,
    })
    producer = Producer({**config, "enable.idempotence": True, "message.timeout.ms": 25000})
    consumer.subscribe(list(TOPICS), on_assign=assign_at_checkpoint)
    print(f"Subscribed as {client_id}; {sum(map(len, assertions.rules.values()))} CEL rules", flush=True)
    try:
        while True:
            messages = consumer.consume(100, timeout=1)
            offsets = {}
            events = []

            for message in messages:
                if message.error():
                    raise KafkaException(message.error())
                events.extend(assertions.events(message))
                tp = message.topic(), message.partition()
                offsets[tp] = TopicPartition(*tp, message.offset() + 1)
            publish(producer, events)
            if offsets:
                commit(consumer, list(offsets.values()))
            if events:
                print(f"Published {len(events)} dataquality events", flush=True)
    finally:
        consumer.close()


def read_back(assertions, config):
    cluster = quote(os.environ["KAFKA_CLUSTER_ID"], safe="")
    base = os.environ["KAFKA_REST_ENDPOINT"].rstrip("/") + f"/kafka/v3/clusters/{cluster}/consumer-groups/{GROUP}"
    auth = base64.b64encode(f"{config['sasl.username']}:{config['sasl.password']}".encode()).decode()

    def get(path):
        req = Request(base + path, headers={"Authorization": f"Basic {auth}"})
        with urlopen(req, timeout=10) as response:
            return json.load(response)

    info = get("")
    expected_client = f"{GROUP}-{assertions.digest[:12]}"
    clients = sorted(member["client_id"] for member in get("/consumers")["data"])
    consumer = Consumer({**config, "group.id": GROUP, "enable.auto.commit": False})
    try:
        metadata = consumer.list_topics(timeout=8)
        partitions = [TopicPartition(topic, p) for topic in TOPICS for p in metadata.topics[topic].partitions]
        offsets = consumer.committed(partitions, timeout=8)
    finally:
        consumer.close()
    recorded = [item for item in offsets if item.offset >= 0 and not item.error]
    topics = sorted({item.topic for item in recorded})
    print(json.dumps({
        "group": GROUP, "state": info["state"], "expected_client": expected_client,
        "clients": clients, "topics": topics, "partitions_with_offsets": len(recorded),
        "cel_sha256": assertions.digest,
    }, sort_keys=True))
    if info["state"] != "STABLE" or clients != [expected_client] or len(recorded) != len(partitions):
        raise SystemExit("Kafka does not report the expected rule version and offsets for both topics")


def read_event(config, event_id=None):
    consumer = Consumer({**config, "group.id": f"{GROUP}-read-back", "enable.auto.commit": False})
    try:
        partitions = consumer.list_topics(OPS_TOPIC, timeout=8).topics[OPS_TOPIC].partitions
        assignments = []
        for partition in partitions:
            low, high = consumer.get_watermark_offsets(TopicPartition(OPS_TOPIC, partition), timeout=5)
            assignments.append(TopicPartition(OPS_TOPIC, partition, max(low, high - 100)))
        consumer.assign(assignments)
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            msg = consumer.poll(1)
            if msg is None or msg.error() or not (msg.value() or b"").startswith(b"{"):
                continue
            event = json.loads(msg.value())
            if (event.get("source") == SOURCE and msg.key() == event["event_id"].encode()
                    and (event_id is None or event_id == event["event_id"])):
                print(event_json_line(event))
                return
        raise SystemExit("No recent runtime violation observed")
    finally:
        consumer.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run", "read-back", "read-event"])
    parser.add_argument("--event-id", help="limit read-event to one specific event ID")
    args = parser.parse_args()
    config = kafka_config()
    if args.command == "read-event":
        read_event(config, args.event_id)
    else:
        command = run if args.command == "run" else read_back
        command(Assertions(), config)


if __name__ == "__main__":
    main()
