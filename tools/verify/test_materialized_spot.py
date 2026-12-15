#!/usr/bin/env python3
"""Fixture proofs for materialized-table spot checks. No network."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_materialized_spot import (  # noqa: E402
    ENRICHED_SUBJECT,
    ENRICHED_TOPIC,
    INSIGHTS_SUBJECT,
    INSIGHTS_TOPIC,
    RAW_TOPIC,
    QueryBatch,
    batch_from_iceberg_metadata,
    classify_query_error,
    evaluate,
    load_committed_schema,
    query_lightning,
    rows_from_lightning_payload,
)
from fixtures.materialized_spot.claim_96_2 import build as build_claim  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def _batch(topic: str, rows: list[dict], **kwargs: object) -> QueryBatch:
    return QueryBatch(topic=topic, backend="fixture", rows=rows, **kwargs)  # type: ignore[arg-type]


class Claim96Vehicles2Alerts(unittest.TestCase):
    def setUp(self) -> None:
        self.claim = build_claim()
        self.enriched_schema = load_committed_schema(ENRICHED_SUBJECT)
        self.insights_schema = load_committed_schema(INSIGHTS_SUBJECT)

    def _evaluate(self, claim: dict, **overrides: object):
        enriched_rows = overrides.get("enriched", claim["enriched"])
        raw_rows = overrides.get("raw", claim["raw"])
        insight_rows = overrides.get("insights", claim["insights"])
        return evaluate(
            enriched=_batch(ENRICHED_TOPIC, enriched_rows),  # type: ignore[arg-type]
            raw=_batch(RAW_TOPIC, raw_rows),  # type: ignore[arg-type]
            insights=_batch(INSIGHTS_TOPIC, insight_rows),  # type: ignore[arg-type]
            enriched_schema=self.enriched_schema,
            insights_schema=self.insights_schema,
            expect_vehicles=claim["expect_vehicles"],
            expect_alerts=claim["expect_alerts"],
        )

    def test_96_vehicles_and_2_alerts_pass(self) -> None:
        report = self._evaluate(self.claim)
        self.assertTrue(report.ok, report.failures)
        self.assertEqual(report.summary["enriched_rows"], 96)
        self.assertEqual(report.summary["raw_rows"], 96)
        self.assertEqual(report.summary["insights_alerts"], 2)
        self.assertGreater(report.summary["insights_vehicle_class"], 0)

    def test_count_gap_fails(self) -> None:
        claim = self.claim
        report = self._evaluate(claim, raw=claim["raw"][:50])
        self.assertFalse(report.ok)
        self.assertTrue(any(item.startswith("COUNT:") for item in report.failures))

    def test_stale_enriched_fails_freshness(self) -> None:
        stale = []
        for row in self.claim["enriched"]:
            copy = dict(row)
            copy["event_ts"] = (row["feed_timestamp"] - 3600) * 1000
            copy["feed_timestamp"] = row["feed_timestamp"] - 3600
            stale.append(copy)
        report = self._evaluate(self.claim, enriched=stale)
        self.assertTrue(any(item.startswith("FRESHNESS:") for item in report.failures))

    def test_missing_alert_class_fails_the_claim(self) -> None:
        vehicle_only = [row for row in self.claim["insights"] if row["signal"] != "service_summary"]
        report = self._evaluate(self.claim, insights=vehicle_only)
        self.assertTrue(any(item.startswith("CLAIM_ALERTS:") for item in report.failures))

    def test_unknown_column_fails_schema(self) -> None:
        rows = [dict(self.claim["enriched"][0], not_a_field="x")]
        # One enriched row against 96 raw rows fails the count too; pin both sides to one row
        # and drop the vehicle/alert expectations by using the claim counts only when equal.
        report = evaluate(
            enriched=_batch(ENRICHED_TOPIC, rows),
            raw=_batch(RAW_TOPIC, [self.claim["raw"][0]]),
            insights=_batch(INSIGHTS_TOPIC, self.claim["insights"]),
            enriched_schema=self.enriched_schema,
            insights_schema=self.insights_schema,
        )
        self.assertTrue(any("SCHEMA_UNKNOWN_FIELD" in item and "not_a_field" in item for item in report.failures))

    def test_missing_vehicle_id_fails_identity(self) -> None:
        row = dict(self.claim["enriched"][0])
        row["vehicle_id"] = None
        report = evaluate(
            enriched=_batch(ENRICHED_TOPIC, [row]),
            raw=_batch(RAW_TOPIC, [self.claim["raw"][0]]),
            insights=_batch(INSIGHTS_TOPIC, self.claim["insights"]),
            enriched_schema=self.enriched_schema,
            insights_schema=self.insights_schema,
        )
        self.assertTrue(any(item.startswith("SCHEMA_IDENTITY:") for item in report.failures))

    def test_string_encoded_numbers_match_the_subject(self) -> None:
        row = dict(self.claim["enriched"][0])
        row["event_ts"] = str(row["event_ts"])
        row["latitude"] = "42.33"
        report = evaluate(
            enriched=_batch(ENRICHED_TOPIC, [row]),
            raw=_batch(RAW_TOPIC, [self.claim["raw"][0]]),
            insights=_batch(INSIGHTS_TOPIC, self.claim["insights"]),
            enriched_schema=self.enriched_schema,
            insights_schema=self.insights_schema,
        )
        self.assertFalse(any(item.startswith("SCHEMA_TYPE:") for item in report.failures), report.failures)

    def test_truncated_count_fails_closed(self) -> None:
        report = evaluate(
            enriched=QueryBatch(topic=ENRICHED_TOPIC, backend="fixture", rows=self.claim["enriched"], truncated=True),
            raw=_batch(RAW_TOPIC, self.claim["raw"]),
            insights=_batch(INSIGHTS_TOPIC, self.claim["insights"]),
            enriched_schema=self.enriched_schema,
            insights_schema=self.insights_schema,
            expect_vehicles=96,
            expect_alerts=2,
        )
        self.assertTrue(any("row cap" in item for item in report.failures))

    def test_lightning_payload_lowercases_columns(self) -> None:
        payload = {
            "result": {
                "schema": {"columns": [{"name": "VEHICLE_ID"}, {"name": "EVENT_TS"}]},
                "data": [["v001", "1734100463000"]],
            }
        }
        rows, truncated = rows_from_lightning_payload(payload, max_rows=10)
        self.assertEqual(rows, [{"vehicle_id": "v001", "event_ts": "1734100463000"}])
        self.assertFalse(truncated)

    def test_lightning_query_uses_the_table_and_stops_on_auth_failure(self) -> None:
        calls: list[str] = []

        def opener(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
            calls.append(url)
            self.assertIn(b"detroit.transit.enriched.vehicle_positions", body)
            self.assertNotIn(b"COUNT(", body)
            return 401, b'{"message":"auth"}'

        batch = query_lightning(
            ENRICHED_TOPIC,
            api_key="key",
            api_secret="secret",
            env_id="env-n9y8kv",
            cluster_id="lkc-81owqp7",
            opener=opener,
        )
        self.assertEqual(calls, ["https://sql.us-east-1.aws.confluent.cloud/query/v1"])
        self.assertIn("HTTP 401", batch.error or "")

    def test_retract_changelog_is_not_a_table_query(self) -> None:
        console = (
            "Bad Request: This topic has an unsupported changelog mode of retract. "
            "Only append, upsert changelog mode(s) are currently supported."
        )
        report = evaluate(
            enriched=QueryBatch(topic=ENRICHED_TOPIC, backend="lightning", error=console),
            raw=_batch(RAW_TOPIC, self.claim["raw"][:1]),
            insights=_batch(INSIGHTS_TOPIC, self.claim["insights"]),
            enriched_schema=self.enriched_schema,
            insights_schema=self.insights_schema,
        )
        self.assertFalse(report.ok)
        self.assertTrue(any(item.startswith("CHANGELOG_MODE:") for item in report.failures))
        self.assertFalse(any("Messages view" in item and item.startswith("PASS") for item in report.failures))
        named = classify_query_error("enriched", ENRICHED_TOPIC, console)
        self.assertIn("append or upsert", named)
        self.assertIn("03_enrich_vehicle_positions.sql", named)

    def test_enrich_sql_declares_upsert_for_the_spot_check(self) -> None:
        sql = (ROOT / "flink" / "sql" / "03_enrich_vehicle_positions.sql").read_text(encoding="utf-8")
        self.assertIn("PRIMARY KEY (`key`) NOT ENFORCED", sql)
        self.assertIn("'changelog.mode' = 'upsert'", sql)
        self.assertIn("detroit-transit-enrich-vehicle-positions-upsert", sql)

    def test_iceberg_snapshot_count_is_the_record(self) -> None:
        metadata = {
            "current-schema-id": 1,
            "schemas": [
                {
                    "schema-id": 1,
                    "fields": [
                        {"name": "vehicle_id", "type": "string"},
                        {"name": "route_id", "type": "string"},
                        {"name": "event_ts", "type": "long"},
                        {"name": "feed_timestamp", "type": "long"},
                        {"name": "latitude", "type": "double"},
                        {"name": "longitude", "type": "double"},
                        {"name": "not_in_subject", "type": "string"},
                    ],
                }
            ],
            "snapshots": [{"summary": {"total-records": "96"}}],
        }
        batch = batch_from_iceberg_metadata(ENRICHED_TOPIC, metadata)
        self.assertEqual(batch.snapshot_count, 96)
        report = evaluate(
            enriched=batch,
            raw=_batch(RAW_TOPIC, self.claim["raw"]),
            insights=_batch(INSIGHTS_TOPIC, self.claim["insights"]),
            enriched_schema=self.enriched_schema,
            insights_schema=self.insights_schema,
            expect_vehicles=96,
            expect_alerts=2,
        )
        self.assertTrue(any("SCHEMA_UNKNOWN_FIELD" in item and "not_in_subject" in item for item in report.failures))
        self.assertTrue(any(item.startswith("SCHEMA_FIELDS:") for item in report.failures))
        self.assertEqual(report.summary["enriched_rows"], 96)


if __name__ == "__main__":
    unittest.main()
