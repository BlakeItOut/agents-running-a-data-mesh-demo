#!/usr/bin/env python3
"""Behavior tests for manufactured billing events. No network."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "ops_events"))
sys.path.insert(0, str(ROOT / ".github" / "scripts"))

import billing_dry_run  # noqa: E402
import billing_layer2  # noqa: E402
from billing_cycle import complete_cycle  # noqa: E402
from billing_model import advance_control  # noqa: E402

DISPATCH = ROOT / "tools" / "dispatcher" / "dispatch.py"


def _types(path: Path) -> list[str]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line)["type"])
    return out


class TestControlStep(unittest.TestCase):
    def test_one_below_target_reading_does_not_emit(self) -> None:
        kinds, state = advance_control({"variance_pct": -0.4}, {"consecutive_below": 0})
        self.assertEqual(kinds, [])
        self.assertEqual(state["consecutive_below"], 1)

    def test_two_consecutive_below_target_readings_emit(self) -> None:
        _, state = advance_control({"variance_pct": -0.2}, {"consecutive_below": 0})
        kinds, state = advance_control({"variance_pct": -0.5}, state)
        self.assertEqual(kinds, ["billing.runrate_below_target"])
        self.assertEqual(state["consecutive_below"], 2)

    def test_non_negative_variance_resets_the_streak(self) -> None:
        kinds, state = advance_control(
            {"variance_pct": 0.1, "operating_overrun": False, "build_envelope_exhausted": False},
            {"consecutive_below": 3, "build_exhausted_emitted": False},
        )
        self.assertEqual(kinds, [])
        self.assertEqual(state["consecutive_below"], 0)

    def test_overrun_and_exhausted_once_per_spell(self) -> None:
        fields = {"variance_pct": 1.0, "operating_overrun": True, "build_envelope_exhausted": True}
        kinds, state = advance_control(fields, {"consecutive_below": 2})
        self.assertEqual(
            kinds,
            ["billing.operating_overrun", "billing.build_envelope_exhausted"],
        )
        kinds_again, _state = advance_control(fields, state)
        self.assertEqual(kinds_again, ["billing.operating_overrun"])


class TestCycleCompletion(unittest.TestCase):
    def test_dispatcher_and_gardener_cost_classes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ops-events.jsonl"
            state = Path(tmp) / "runrate-state.json"
            when = "2026-12-13T19:40:00.000Z"
            complete_cycle(
                caller="gardener",
                role="gardener",
                tokens_in=10,
                tokens_out=5,
                model="grok-4.7",
                repo="BlakeItOut/agents-running-a-data-mesh-demo",
                actor="gardener",
                log_path=log,
                state_path=state,
                cycle_id="g",
                occurred_at=when,
                now=when,
                no_kafka=True,
            )
            complete_cycle(
                caller="dispatcher",
                role="builder",
                tokens_in=20,
                tokens_out=5,
                model="grok-4.7",
                repo="BlakeItOut/agents-running-a-data-mesh-demo",
                actor="dispatcher",
                log_path=log,
                state_path=state,
                cycle_id="b",
                occurred_at=when,
                now=when,
                no_kafka=True,
            )
            events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
            usage = [ev for ev in events if ev["type"] == "billing.grokbuild.cycle_usage"]
            self.assertEqual(
                [ev["payload"]["cost_class"] for ev in usage],
                ["operating", "build"],
            )
            self.assertTrue(all(ev["payload"]["sourcing"] == "self-reported" for ev in usage))
            self.assertIn("agent.cycle.started", _types(log))
            self.assertIn("agent.cycle.completed", _types(log))
            self.assertIn("billing.runrate", _types(log))
            again = complete_cycle(
                caller="gardener",
                role="gardener",
                tokens_in=10,
                tokens_out=5,
                model="grok-4.7",
                repo="BlakeItOut/agents-running-a-data-mesh-demo",
                actor="gardener",
                log_path=log,
                state_path=state,
                cycle_id="g",
                occurred_at=when,
                now=when,
                no_kafka=True,
            )
            self.assertEqual(again, [])
            self.assertEqual(_types(log).count("billing.grokbuild.cycle_usage"), 2)

    def test_missing_dashboard_figures_emit_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ops-events.jsonl"
            code = billing_layer2.main(
                [
                    "--from-file",
                    str(Path(tmp) / "absent.json"),
                    "--log-file",
                    str(log),
                    "--state-file",
                    str(Path(tmp) / "snap.json"),
                    "--no-kafka",
                ]
            )
            self.assertEqual(code, 0)
            self.assertFalse(log.exists())


class TestDryRun(unittest.TestCase):
    def test_fixture_emits_control_events_and_skips_unchanged_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            counts = billing_dry_run.run(
                ROOT / "tools" / "ops_events" / "fixtures" / "billing-cycles.json",
                Path(tmp),
                None,
            )
        self.assertEqual(counts["billing.grokbuild.cycle_usage"], 2)
        self.assertEqual(counts["billing.grokbuild.usage_snapshot"], 2)
        self.assertEqual(counts["agent.cycle.started"], 2)
        self.assertEqual(counts["agent.cycle.completed"], 2)
        self.assertGreaterEqual(counts["billing.runrate"], 4)
        self.assertGreaterEqual(counts["billing.runrate_below_target"], 1)
        self.assertGreaterEqual(counts["billing.operating_overrun"], 1)
        self.assertGreaterEqual(counts["billing.build_envelope_exhausted"], 1)


class TestDispatcherHook(unittest.TestCase):
    def test_dispatcher_emits_self_report_when_counts_are_in_the_environment(self) -> None:
        env = os.environ.copy()
        env["CURSOR_API_KEY"] = ""
        env.pop("GITHUB_EVENT_NAME", None)
        env.pop("GITHUB_EVENT_PATH", None)
        env["BILLING_TOKENS_IN"] = "15"
        env["BILLING_TOKENS_OUT"] = "5"
        env["BILLING_MODEL"] = "grok-4.7"
        env["BILLING_ROLE"] = "fleet"
        env["BILLING_CYCLE_ID"] = "dispatcher-hook"
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ops-events.jsonl"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(DISPATCH),
                    "--dry-run",
                    "--trigger",
                    "pr_merged",
                    "--no-github",
                    "--revert-rate",
                    "0",
                    "--now",
                    "2026-12-13T18:00:00+00:00",
                    "--log-file",
                    str(log),
                ],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
        kinds = [ev["type"] for ev in events]
        self.assertIn("agent.dispatcher.launched", kinds)
        usage = next(ev for ev in events if ev["type"] == "billing.grokbuild.cycle_usage")
        self.assertEqual(usage["payload"]["cost_class"], "operating")
        self.assertEqual(usage["payload"]["role"], "fleet")
        self.assertEqual(usage["payload"]["caller"], "dispatcher")
        self.assertEqual(usage["payload"]["tokens_in"], 15)
        self.assertIn("agent.cycle.completed", kinds)


if __name__ == "__main__":
    unittest.main()
