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
    def test_compute_fields(self) -> None:
        now = datetime(2026, 12, 12, 20, 0, 0, tzinfo=timezone.utc)
        events = [
            oe.make_event(
                "billing.grokbuild.cycle_usage",
                repo="a/b",
                actor="agent",
                payload={"tokens_in": 1000, "tokens_out": 500, "est_cost_usd": 0.03, "sourcing": "self-reported"},
                occurred_at=(now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            )
        ]
        rr = oe.compute_runrate(
            events=events,
            credit_grant_balance_usd=2.0,
            included_allowance_tokens_remaining=100_000,
            now=now,
        )
        self.assertIn("tokens_per_hour_rolling_1h", rr)
        self.assertIn("required_tokens_per_hour", rr)
        self.assertIn("variance_pct", rr)
        self.assertGreater(rr["hours_to_deadline"], 0)
        self.assertAlmostEqual(rr["reservoir_remaining_tokens_est"], 100_000 + 2.0 * oe.BLENDED_TOKENS_PER_USD)

    def test_below_target_state_machine(self) -> None:
        # Import runrate CLI logic lightly via consecutive check helpers.
        self.assertTrue(oe.gardeners_for("billing.runrate_below_target"))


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


if __name__ == "__main__":
    unittest.main()
