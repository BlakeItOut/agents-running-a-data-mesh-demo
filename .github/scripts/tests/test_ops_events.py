#!/usr/bin/env python3
"""Unit tests for ops_events + run-rate helpers (no network)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ops_events as oe  # noqa: E402


class TestGateParse(unittest.TestCase):
    def test_table_rows(self) -> None:
        body = """
## Verify gate
| Check | Result |
| --- | --- |
| ODPS / ODCS | PASS |
| Terraform | PASS |
| DDOT feeds | SKIP |
"""
        self.assertEqual(
            oe.parse_gate_results(body),
            {"ODPS / ODCS": "PASS", "Terraform": "PASS", "DDOT feeds": "SKIP"},
        )


class TestEnvelope(unittest.TestCase):
    def test_make_event_namespaced(self) -> None:
        ev = oe.make_event(
            "billing.runrate",
            repo="BlakeItOut/agents-running-a-data-mesh-demo",
            actor="test",
            payload={"variance_pct": -0.1},
        )
        self.assertEqual(ev["family"], "billing")
        self.assertEqual(ev["topic"], oe.OPS_TOPIC)

    def test_unknown_type(self) -> None:
        with self.assertRaises(ValueError):
            oe.make_event("nope.event", repo="a/b", actor="x")


class TestRunrate(unittest.TestCase):
    def test_compute_fields_split_classes(self) -> None:
        now = datetime(2026, 12, 12, 20, 0, 0, tzinfo=timezone.utc)
        ts = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        events = [
            oe.make_event(
                "billing.grokbuild.cycle_usage",
                repo="a/b",
                actor="builder",
                payload={
                    "tokens_in": 2000,
                    "tokens_out": 1000,
                    "est_cost_usd": 0.06,
                    "cost_class": "build",
                    "role": "builder",
                    "sourcing": "self-reported",
                },
                occurred_at=ts,
            ),
            oe.make_event(
                "billing.grokbuild.cycle_usage",
                repo="a/b",
                actor="gardener",
                payload={
                    "tokens_in": 400,
                    "tokens_out": 100,
                    "est_cost_usd": 0.01,
                    "cost_class": "operating",
                    "role": "gardener",
                    "sourcing": "self-reported",
                },
                occurred_at=ts,
            ),
        ]
        rr = oe.compute_runrate(
            events=events,
            credit_grant_balance_usd=2.0,
            included_allowance_tokens_remaining=100_000,
            now=now,
        )
        self.assertEqual(rr["operating"]["tokens_per_hour_rolling_1h"], 500.0)
        self.assertEqual(rr["build"]["tokens_per_hour_rolling_1h"], 3000.0)
        self.assertEqual(rr["combined"]["tokens_per_hour_rolling_1h"], 3500.0)
        self.assertAlmostEqual(rr["reservoir_remaining_tokens_est"], 100_000 + 2.0 * oe.BLENDED_TOKENS_PER_USD)
        self.assertEqual(rr["operating_reserve_safety_factor"], 1.5)
        self.assertGreater(rr["operating_reserve_tokens"], 0)
        self.assertGreaterEqual(rr["build_envelope_tokens"], 0)
        self.assertEqual(rr["variance_scope"], "build")
        self.assertEqual(rr["variance_pct"], rr["build"]["variance_pct"])
        self.assertEqual(rr["build"]["actual_tokens_per_hour"], 3000.0)
        self.assertEqual(rr["operating"]["actual_tokens_per_hour"], 500.0)
        self.assertIn("required_tokens_per_hour", rr["operating"])
        self.assertIn("variance_pct", rr["operating"])
        self.assertIn("required_tokens_per_hour", rr["combined"])
        self.assertIn("variance_pct", rr["combined"])
        self.assertIn("billing.operating_overrun", oe.EVENT_TYPES)
        self.assertIn("billing.build_envelope_exhausted", oe.EVENT_TYPES)

    def test_role_cost_class(self) -> None:
        self.assertEqual(oe.cost_class_for_role("gardener"), "operating")
        self.assertEqual(oe.cost_class_for_role("submission"), "operating")
        self.assertEqual(oe.cost_class_for_role("builder"), "build")
        self.assertEqual(oe.cost_class_for_role("flink"), "build")

    def test_below_target_state_machine(self) -> None:
        self.assertTrue(oe.gardeners_for("billing.runrate_below_target"))
        self.assertIn("budget", oe.gardeners_for("billing.operating_overrun"))


class TestCyclelog(unittest.TestCase):
    def test_append_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CYCLELOG.md"
            path.write_text(
                "# CYCLELOG\n\n| date | unit | PR | gate result |\n| --- | --- | --- | --- |\n",
                encoding="utf-8",
            )
            row = oe.build_cyclelog_row(
                pr_number=42,
                title="DDOT poller",
                gate_results={"Terraform": "PASS"},
                date="2026-12-12",
            )
            self.assertTrue(oe.append_cyclelog_entry(path, row, 42))
            self.assertFalse(oe.append_cyclelog_entry(path, row, 42))


class TestSchemaEnumCoverage(unittest.TestCase):
    def test_schema_matches_event_types(self) -> None:
        schema_path = (
            Path(__file__).resolve().parents[3]
            / "data-products"
            / "build-events"
            / "schemas"
            / "event-envelope.schema.json"
        )
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        enum = set(schema["properties"]["type"]["enum"])
        self.assertEqual(enum, set(oe.EVENT_TYPES))

    def test_avro_symbols_match_event_types(self) -> None:
        avro_path = (
            Path(__file__).resolve().parents[3]
            / "data-products"
            / "build-events"
            / "schemas"
            / "event-envelope.avsc"
        )
        avro = json.loads(avro_path.read_text(encoding="utf-8"))
        symbols: set[str] = set()
        for field in avro["fields"]:
            type_def = field.get("type")
            if isinstance(type_def, dict) and type_def.get("type") == "enum" and field.get("name") == "type":
                symbols = set(type_def["symbols"])
        self.assertEqual(symbols, {oe.avro_symbol(t) for t in oe.EVENT_TYPES})
        self.assertIn("escalation", oe.gardeners_for("agent.dispatcher.escalated"))


if __name__ == "__main__":
    unittest.main()
