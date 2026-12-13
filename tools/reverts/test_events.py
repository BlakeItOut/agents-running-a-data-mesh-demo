#!/usr/bin/env python3
"""Stdlib tests for revert event helpers."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from events import (  # noqa: E402
    DEFAULT_LOG,
    append_event,
    load_events,
    make_event,
    merge_ledger_payload,
)


class EventsTest(unittest.TestCase):
    def test_make_event_revert_opened(self) -> None:
        ev = make_event(
            "revert.opened",
            repo="BlakeItOut/agents-running-a-data-mesh-demo",
            actor="github-actions[bot]",
            pr_number=99,
            payload=merge_ledger_payload(
                sha="abc123",
                subject="Merge pull request #42 from x",
                kind="merge",
                automated=True,
                confidence="high",
                gate_run_url="https://example.com/run/1",
                reverted_sha="abc123",
            ),
        )
        self.assertEqual(ev["type"], "revert.opened")
        self.assertEqual(ev["pr_number"], 99)
        self.assertEqual(ev["payload"]["automated"], True)
        self.assertIn("event_id", ev)
        self.assertIn("occurred_at", ev)

    def test_unknown_type_rejected(self) -> None:
        with self.assertRaises(ValueError):
            make_event("daily.job", repo="a/b", actor="x")

    def test_append_and_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            ev1 = make_event("pr.merged", repo="a/b", actor="bot", pr_number=1)
            ev2 = make_event(
                "revert.merged",
                repo="a/b",
                actor="bot",
                pr_number=2,
                payload={"sha": "deadbeef"},
            )
            append_event(path, ev1)
            append_event(path, ev2)
            loaded = load_events(path)
            self.assertEqual(len(loaded), 2)
            self.assertEqual(loaded[0]["type"], "pr.merged")
            self.assertEqual(loaded[1]["payload"]["sha"], "deadbeef")

    def test_default_log_path(self) -> None:
        self.assertEqual(DEFAULT_LOG, Path("artifacts/build-events/events.jsonl"))


if __name__ == "__main__":
    unittest.main()
