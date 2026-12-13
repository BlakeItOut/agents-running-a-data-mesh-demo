#!/usr/bin/env python3
"""Verify deployed Flink state assertions, or execute their SELECT-only fixtures."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import deploy_flink_statements_api as flink

ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / "flink/data-quality"
NAME = "detroit-transit-data-quality"
EXPECTED = {
    "vehicle-off-route": {
        "vehicle.id.required", "vehicle.position.detroit_bounds",
        "vehicle.speed.range", "vehicle.bearing.range", "vehicle.stop.complete",
        "vehicle.event_time.freshness",
    },
    "vehicle-missing": {
        "vehicle.position.required", "vehicle.event_time.required",
        "vehicle.position.detroit_bounds",
    },
    "route-bad": {
        "insight.core.required", "insight.route.fields.required", "insight.route.counts.range",
        "insight.route.speed.range", "insight.window.order", "insight.event_time.freshness",
    },
    "alert|bad": {"insight.alert.header.required", "insight.event_time.required"},
}


def query(source: str) -> str:
    return "WITH\n" + "\n".join(
        (SQL / name).read_text().strip() for name in (source, "assertions.sql")
    )


def digest(sql: str) -> str:
    return hashlib.sha256(sql.strip().encode()).hexdigest()


class API:
    def __init__(self) -> None:
        e = os.environ
        self.env = e["FLINK_ENV_ID"]
        self.org = e["FLINK_ORG_ID"]
        self.pool = e["FLINK_COMPUTE_POOL_ID"]
        self.principal = e["FLINK_PRINCIPAL_ID"]
        self.auth = flink._auth_header(e["FLINK_API_KEY"], e["FLINK_API_SECRET"])
        self.url = flink._statements_url(e["FLINK_REST_ENDPOINT"], self.org, self.env)
        self.properties = {
            "sql.current-catalog": e["FLINK_CATALOG_NAME"],
            "sql.current-database": e["FLINK_DATABASE_NAME"],
            "sql.local-time-zone": "UTC",
        }

    def request(self, method: str, suffix: str = "", body: dict | None = None) -> dict:
        code, result = flink._request(method, self.url + suffix, auth=self.auth, body=body, timeout=15)
        if code not in (200, 201, 202, 204):
            raise SystemExit(f"Flink {method} {suffix or '/'} HTTP {code}: {flink._detail(result)}")
        return result

    def run_bounded(self, sql: str) -> list:
        name = f"{NAME}-verify-{uuid.uuid4().hex[:8]}"
        suffix = "/" + name
        self.request("POST", body={
            "name": name, "organization_id": self.org, "environment_id": self.env,
            "spec": {
                "statement": sql, "compute_pool_id": self.pool, "principal": self.principal,
                "properties": self.properties, "stopped": False,
            },
        })
        try:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                status = self.request("GET", suffix)
                phase = flink._phase(status)
                if phase == "COMPLETED":
                    break
                if phase in flink.TERMINAL_BAD or phase == "STOPPED":
                    raise SystemExit(f"{name} {phase}: {flink._detail(status)}")
                time.sleep(2)
            else:
                raise SystemExit(f"timed out waiting for {name}: {phase}")

            print(f"{name}: {phase}")
            path = suffix + "/results"
            rows = []
            seen = set()
            next_path = path
            while next_path and next_path not in seen and time.monotonic() < deadline:
                seen.add(next_path)
                page = self.request("GET", next_path)
                rows.extend(item["row"] for item in page["results"]["data"])
                next_url = page["metadata"].get("next")
                query_string = urlsplit(next_url).query if next_url else ""
                next_path = path + "?" + query_string if query_string else ""
            if next_path:
                raise SystemExit("Flink results pagination did not terminate")
            return rows
        finally:
            # Only this finite, uniquely named verification statement, never the runtime job.
            self.request("DELETE", suffix)


def envelope_validator():
    from jsonschema import Draft202012Validator, FormatChecker

    envelope = ROOT / "data-products/build-events/schemas/event-envelope.schema.json"
    return Draft202012Validator(json.loads(envelope.read_text()), format_checker=FormatChecker())


def verify_fixtures(api: API) -> None:
    validator = envelope_validator()
    sql = query("fixture_sources.sql")
    rows = api.run_bounded(sql + "\nSELECT source_key, envelope FROM envelopes")
    observed: dict[str, set[str]] = {}
    ids = set()
    for source_key, row in rows:
        event = json.loads(row)
        validator.validate(event)
        p = event["payload"]
        rule = p["signal"]
        freshness = rule.endswith(".freshness")
        expected_type = (
            "dataquality.topic.freshness_breached" if freshness else "dataquality.contract.validation_failed"
        )
        if (event["type"], p["gardener"], p["verdict"]) != (expected_type, "feed" if freshness else "contract", "fail"):
            raise SystemExit(f"wrong route for {rule}: {event['type']} / {p['gardener']}")
        if event["event_id"] in ids:
            raise SystemExit(f"duplicate violation event id: {event['event_id']}")
        ids.add(event["event_id"])
        observed.setdefault(source_key, set()).add(rule)
    if observed != EXPECTED:
        raise SystemExit(f"unexpected violations: {observed}")
    print(json.dumps({key: sorted(rules) for key, rules in observed.items()}, sort_keys=True))
    print(f"PASS: {len(rows)} expected ops envelopes; no events for healthy fixtures")


def verify_ops_topic() -> None:
    """Read recent records without committing offsets or writing fixtures."""
    from confluent_kafka import Consumer, TopicPartition

    e = os.environ
    validator = envelope_validator()
    topic = "detroit.transit.ops.events"
    consumer = Consumer({
        "bootstrap.servers": e["KAFKA_BOOTSTRAP_SERVERS"],
        "security.protocol": "SASL_SSL", "sasl.mechanisms": "PLAIN",
        "sasl.username": e["KAFKA_API_KEY"], "sasl.password": e["KAFKA_API_SECRET"],
        "group.id": f"{NAME}-verify", "enable.auto.commit": False,
    })
    try:
        metadata = consumer.list_topics(topic, timeout=8).topics[topic]
        ends = {}
        assignments = []
        for partition in metadata.partitions:
            low, high = consumer.get_watermark_offsets(TopicPartition(topic, partition), timeout=5)
            if high > low:
                ends[partition] = high
                assignments.append(TopicPartition(topic, partition, max(low, high - 100)))
        consumer.assign(assignments)
        deadline = time.monotonic() + 15
        while ends and time.monotonic() < deadline:
            record = consumer.poll(1)
            if record is None:
                continue
            if record.error():
                raise SystemExit(str(record.error()))
            if record.offset() + 1 >= ends.get(record.partition(), 0):
                ends.pop(record.partition(), None)
            if not record.value() or not record.value().startswith(b"{"):
                continue
            event = json.loads(record.value())
            if event.get("source") != "flink.data-quality":
                continue
            validator.validate(event)
            if record.key() != event["event_id"].encode():
                raise SystemExit("Kafka key does not match the event id")
            print(json.dumps({
                "event_id": event["event_id"], "type": event["type"], "topic": topic,
                "partition": record.partition(), "offset": record.offset(),
                "source_topic": event["payload"]["topic_name"], "rule": event["payload"]["signal"],
            }, sort_keys=True))
            return
        raise SystemExit("no recent Flink data quality envelope was observed on the ops topic")
    finally:
        consumer.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["read-back", "dry-run", "ops-read-back"])
    parser.add_argument("--expected-sha", help="statement_sha256 output of the isolated Terraform root")
    args = parser.parse_args()
    if args.mode == "ops-read-back":
        verify_ops_topic()
        return
    if args.mode == "read-back" and not args.expected_sha:
        parser.error("read-back requires --expected-sha")
    api = API()
    if args.mode == "dry-run":
        verify_fixtures(api)
    else:
        status = api.request("GET", "/" + NAME)
        spec = status["spec"]
        phase = flink._phase(status)
        actual = digest(spec["statement"])
        print(json.dumps({
            "statement": NAME, "environment": api.env, "compute_pool": spec["compute_pool_id"],
            "phase": phase, "sql_sha256": actual,
        }, sort_keys=True))
        if phase != "RUNNING" or actual != args.expected_sha or spec["compute_pool_id"] != api.pool:
            raise SystemExit(f"not the expected running statement: {flink._detail(status)}")


if __name__ == "__main__":
    main()
