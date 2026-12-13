#!/usr/bin/env python3
"""Compatibility tests for cycle_events shim (PR #46 surface)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cycle_events as ce  # noqa: E402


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


class TestRevert(unittest.TestCase):
    def test_revert_title(self) -> None:
        self.assertTrue(ce.is_revert_title("Revert \"broken change\""))
        self.assertFalse(ce.is_revert_title("Add feature"))


if __name__ == "__main__":
    unittest.main()
