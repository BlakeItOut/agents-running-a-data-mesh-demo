#!/usr/bin/env python3
"""Unit tests for cycle_events helpers (no network)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cycle_events as ce  # noqa: E402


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
            ce.parse_gate_results(body),
            {"ODPS / ODCS": "PASS", "Terraform": "PASS", "DDOT feeds": "SKIP"},
        )

    def test_bullet_rows(self) -> None:
        body = "- ODPS/ODCS: **SKIP** (no manifests)\n- Terraform: **PASS**\n"
        got = ce.parse_gate_results(body)
        self.assertEqual(got["Terraform"], "PASS")
        self.assertIn("ODPS/ODCS", got)


class TestNextBacklog(unittest.TestCase):
    def test_explicit_next_line(self) -> None:
        body = "Next BACKLOG: Dimension loaders for schools and stops\n"
        self.assertEqual(
            ce.extract_next_backlog_item(body),
            "Dimension loaders for schools and stops",
        )

    def test_html_marker(self) -> None:
        body = "<!-- cycle-next: BACKLOG #3 portal dims -->"
        self.assertEqual(
            ce.extract_next_backlog_item(body),
            "BACKLOG #3 portal dims",
        )

    def test_absent(self) -> None:
        self.assertIsNone(ce.extract_next_backlog_item("No next item here"))


class TestCyclelogIdempotent(unittest.TestCase):
    def test_append_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CYCLELOG.md"
            path.write_text(
                "# CYCLELOG\n\n| date | unit | PR | gate result |\n| --- | --- | --- | --- |\n",
                encoding="utf-8",
            )
            row = ce.build_cyclelog_row(
                pr_number=42,
                title="DDOT poller",
                gate_results={"Terraform": "PASS"},
                date="2026-12-12",
            )
            self.assertTrue(ce.append_cyclelog_entry(path, row, 42))
            self.assertFalse(ce.append_cyclelog_entry(path, row, 42))
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("| #42 |"), 1)


class TestEnvelope(unittest.TestCase):
    def test_make_event(self) -> None:
        ev = ce.make_event(
            "gate.failed",
            repo="BlakeItOut/agents-running-a-data-mesh-demo",
            actor="github-actions[bot]",
            pr_number=10,
            payload={"failing_checks": ["terraform"]},
            event_id="fixed-id",
        )
        self.assertEqual(ev["type"], "gate.failed")
        self.assertEqual(ev["event_id"], "fixed-id")
        self.assertIn("occurred_at", ev)


if __name__ == "__main__":
    unittest.main()
