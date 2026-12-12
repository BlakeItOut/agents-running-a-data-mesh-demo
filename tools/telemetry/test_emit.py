#!/usr/bin/env python3
"""Stdlib tests for tools/telemetry/emit.py (no collector required)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from emit import append_jsonl, build_envelope, export_otlp_http_span, main


class EmitTests(unittest.TestCase):
    def test_build_envelope_defaults(self) -> None:
        env = build_envelope(
            name="verify-gate",
            status="PASS",
            duration_ms=12.5,
            service="verify-gate",
        )
        self.assertEqual(env["event_type"], "trace.span")
        self.assertEqual(env["name"], "verify-gate")
        self.assertEqual(env["status"], "PASS")
        self.assertEqual(env["duration_ms"], 12.5)
        self.assertEqual(len(env["trace_id"]), 32)
        self.assertEqual(len(env["span_id"]), 16)

    def test_append_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.jsonl"
            append_jsonl(path, {"a": 1})
            append_jsonl(path, {"b": 2})
            lines = path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["a"], 1)

    def test_main_file_only_no_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_file = str(Path(tmp) / "out.jsonl")
            env = os.environ.copy()
            env.pop("OTEL_EXPORTER_OTLP_ENDPOINT", None)
            with mock.patch.dict(os.environ, env, clear=True):
                rc = main(
                    [
                        "--name",
                        "unit",
                        "--status",
                        "PASS",
                        "--duration-ms",
                        "3",
                        "--log-file",
                        log_file,
                    ]
                )
            self.assertEqual(rc, 0)
            data = json.loads(Path(log_file).read_text(encoding="utf-8").strip())
            self.assertEqual(data["name"], "unit")

    def test_otlp_skipped_without_endpoint(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(
                export_otlp_http_span(
                    build_envelope(
                        name="x",
                        status="ok",
                        duration_ms=1,
                        service="test",
                    )
                )
            )


if __name__ == "__main__":
    unittest.main()
