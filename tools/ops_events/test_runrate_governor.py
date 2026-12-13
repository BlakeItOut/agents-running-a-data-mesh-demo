#!/usr/bin/env python3
"""Behavior tests for the run-rate governor. No network, no dashboard."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "ops_events"))
sys.path.insert(0, str(ROOT / ".github" / "scripts"))

import ops_events as oe  # noqa: E402
import runrate_governor as gov  # noqa: E402

REPO = "BlakeItOut/agents-running-a-data-mesh-demo"
NOW = datetime(2026, 12, 13, 19, 0, tzinfo=timezone.utc)
EARLIER = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)


def envelope(event_type: str, payload: dict, *, when: str, event_id: str, source: str = "test") -> dict:
    return oe.make_event(
        event_type,
        repo=REPO,
        actor="test",
        source=source,
        payload=payload,
        event_id=event_id,
        occurred_at=when,
    )


def snapshot(*, credit: float = 10.0, pct: float = 40.0, extra: dict | None = None, when: str = "2026-12-13T18:30:00.000Z") -> dict:
    payload = {
        "included_usage_pct": pct,
        "credit_grant_balance_usd": credit,
        "sourcing": "snapshot",
        "layer": 2,
        "delivery": "polled",
    }
    if extra:
        payload.update(extra)
    return envelope(
        "billing.grokbuild.usage_snapshot",
        payload,
        when=when,
        event_id="snap-1",
        source="billing.layer2.dashboard-snapshot",
    )


def usage(cost_class: str, tokens: int, *, when: str = "2026-12-13T18:40:00.000Z", event_id: str = "usage-1") -> dict:
    return envelope(
        "billing.grokbuild.cycle_usage",
        {
            "tokens_in": tokens,
            "tokens_out": 0,
            "cost_class": cost_class,
            "role": "builder" if cost_class == "build" else "gardener",
            "est_cost_usd": tokens / 1000 * 0.02,
            "sourcing": "self-reported",
            "layer": 1,
            "delivery": "push",
        },
        when=when,
        event_id=event_id,
        source="billing.layer1.self-report",
    )


def prior_below(window: str = "20261213T1800") -> dict:
    return envelope(
        gov.EVALUATED,
        {
            "window_id": window,
            "governor_verdict": "build_below_target",
            "variance_pct": -1.0,
            "build": {"variance_pct": -1.0, "actual_tokens_per_hour": 0, "required_tokens_per_hour": 1000, "envelope_tokens": 1000},
            "build_envelope_exhausted": False,
            "dry_run": False,
        },
        when="2026-12-13T18:00:00.000Z",
        event_id=f"governor-eval-{window}",
        source=gov.SOURCE,
    )


def evaluate(events: list[dict], now: datetime = NOW, *, prior_events: list[dict] | None = None, cap: int = 1) -> gov.Evaluation:
    stream = list(prior_events or []) + list(events)
    fields, snap, allowance = gov.measure(stream, now)
    classes = gov.class_report(fields)
    streak, exhausted_open = gov.resolve_history(stream, None, gov.window_id(now))
    return gov.decide(
        fields=fields,
        classes=classes,
        now=now,
        prior=streak,
        exhausted_open=exhausted_open,
        launchable=["backlog-1-example"],
        launch_cap=cap,
        snapshot_event_id=(snap or {}).get("event_id"),
        reservoir_source="billing.grokbuild.usage_snapshot" if snap else "none",
        allowance_source=allowance if snap else "none",
    )


class TestMeasure(unittest.TestCase):
    def test_layer1_and_snapshot_not_a_dashboard_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dashboard = Path(tmp) / "grokbuild-dashboard.json"
            dashboard.write_text(json.dumps({"credit_grant_balance_usd": 99999, "included_usage_pct": 1}), encoding="utf-8")
            fields, snap, allowance = gov.measure([snapshot(credit=10)], NOW)
        self.assertEqual(snap["event_id"], "snap-1")
        self.assertEqual(allowance, "combined_reservoir")
        self.assertFalse(fields["dashboard_used"])
        self.assertEqual(fields["reservoir_remaining_tokens_est"], 500000.0)
        self.assertTrue(fields["reservoir_known"])

    def test_missing_snapshot_is_unknown_reservoir(self) -> None:
        fields, snap, _allowance = gov.measure([usage("build", 100)], NOW)
        self.assertIsNone(snap)
        self.assertFalse(fields["reservoir_known"])

    def test_class_allowances_set_each_glide(self) -> None:
        event = snapshot(
            credit=0,
            extra={"included_allowances_by_class": {"operating": 1300, "build": 2600}},
        )
        fields, _snap, allowance = gov.measure([event], NOW)
        self.assertEqual(allowance, "included_allowances_by_class")
        self.assertFalse(fields["safety_factor_applied"])
        self.assertEqual(fields["operating_reserve_tokens"], 1300.0)
        self.assertEqual(fields["build_envelope_tokens"], 2600.0)
        classes = gov.class_report(fields)
        self.assertAlmostEqual(classes["build"]["required_tokens_per_hour"], 2600 / fields["hours_to_deadline"], places=2)
        self.assertAlmostEqual(classes["operating"]["required_tokens_per_hour"], 1300 / fields["hours_to_deadline"], places=2)


class TestDecide(unittest.TestCase):
    def test_first_build_miss_does_not_dispatch(self) -> None:
        evaluation = evaluate([snapshot(), usage("build", 10)])
        self.assertEqual(evaluation.governor_verdict, "build_below_target")
        self.assertEqual(evaluation.consecutive_build_below, 1)
        self.assertEqual(evaluation.emit_control, ())
        self.assertFalse(evaluation.dispatch)
        self.assertEqual(evaluation.action_taken, "none")

    def test_second_build_miss_emits_and_names_the_dispatcher(self) -> None:
        evaluation = evaluate([snapshot(), usage("build", 10)], prior_events=[prior_below()])
        self.assertEqual(evaluation.consecutive_build_below, 2)
        self.assertIn(gov.BELOW, evaluation.emit_control)
        self.assertTrue(evaluation.dispatch)
        self.assertEqual(evaluation.action_taken, "dispatch_dispatcher")
        self.assertEqual(evaluation.dispatch_items, ("backlog-1-example",))
        self.assertNotIn(gov.OVERRUN, evaluation.emit_control)

    def test_on_glide_resets_the_streak(self) -> None:
        # Huge build burn against a tiny reservoir is ahead of the glide, not below.
        evaluation = evaluate(
            [snapshot(credit=0.0001), usage("build", 50_000)],
            prior_events=[prior_below()],
        )
        self.assertGreaterEqual(evaluation.build["variance_pct"], 0)
        self.assertEqual(evaluation.consecutive_build_below, 0)
        self.assertEqual(evaluation.governor_verdict, "on_glide")
        self.assertFalse(evaluation.dispatch)

    def test_unknown_reservoir_launches_nothing(self) -> None:
        evaluation = evaluate([usage("build", 10)])
        self.assertEqual(evaluation.governor_verdict, "reservoir_unknown")
        self.assertFalse(evaluation.dispatch)
        self.assertEqual(evaluation.emit_control, ())

    def test_operating_overrun_launches_nothing(self) -> None:
        event = snapshot(credit=0, extra={"included_allowances_by_class": {"operating": 100, "build": 50_000}})
        evaluation = evaluate([event, usage("operating", 10_000, event_id="op")], prior_events=[prior_below()])
        self.assertTrue(evaluation.operating_overrun)
        self.assertFalse(evaluation.build_envelope_exhausted)
        self.assertEqual(evaluation.action_taken, "alarm_operating")
        self.assertIn(gov.OVERRUN, evaluation.emit_control)
        self.assertNotIn(gov.BELOW, evaluation.emit_control)
        self.assertFalse(evaluation.dispatch)

    def test_build_exhaustion_stops_build_actuation_once_per_spell(self) -> None:
        event = snapshot(credit=0, extra={"included_allowances_by_class": {"operating": 5_000, "build": 0}})
        first = evaluate([event])
        self.assertEqual(first.action_taken, "hold_build")
        self.assertIn(gov.EXHAUSTED, first.emit_control)
        self.assertFalse(first.dispatch)
        recorded = envelope(
            gov.EVALUATED,
            {
                "window_id": "20261213T1800",
                "governor_verdict": "build_exhausted",
                "variance_pct": 0,
                "build": {"variance_pct": 0},
                "build_envelope_exhausted": True,
            },
            when="2026-12-13T18:00:00.000Z",
            event_id="governor-eval-20261213T1800",
            source=gov.SOURCE,
        )
        second = evaluate([event], prior_events=[recorded])
        self.assertEqual(second.action_taken, "hold_build")
        self.assertNotIn(gov.EXHAUSTED, second.emit_control)
        self.assertFalse(second.dispatch)

    def test_after_deadline_terminates_and_launches_nothing(self) -> None:
        later = datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)
        evaluation = evaluate([snapshot(), usage("build", 10)], now=later, prior_events=[prior_below()])
        self.assertEqual(evaluation.governor_verdict, "terminate")
        self.assertEqual(evaluation.action_taken, "terminate")
        self.assertTrue(evaluation.disable_workflow)
        self.assertFalse(evaluation.dispatch)
        self.assertEqual(evaluation.emit_control, ())

    def test_positive_evaluation_breaks_the_streak(self) -> None:
        cleared = envelope(
            gov.EVALUATED,
            {
                "window_id": "20261213T1700",
                "governor_verdict": "on_glide",
                "variance_pct": 0.2,
                "build": {"variance_pct": 0.2},
                "build_envelope_exhausted": False,
            },
            when="2026-12-13T17:00:00.000Z",
            event_id="governor-eval-20261213T1700",
            source=gov.SOURCE,
        )
        below = prior_below("20261213T1600")
        below["occurred_at"] = "2026-12-13T16:00:00.000Z"
        evaluation = evaluate([snapshot(), usage("build", 10)], prior_events=[below, cleared])
        self.assertEqual(evaluation.consecutive_build_below, 1)
        self.assertFalse(evaluation.dispatch)


class TestMaterialize(unittest.TestCase):
    def test_lifecycle_and_control_events_use_the_contract(self) -> None:
        evaluation = evaluate([snapshot(), usage("build", 10)], prior_events=[prior_below()])
        fields, _snap, _allowance = gov.measure([snapshot(), usage("build", 10), prior_below()], NOW)
        events = gov.materialize(evaluation, fields, repo=REPO)
        kinds = [event["type"] for event in events]
        self.assertEqual(kinds[0], "agent.cycle.started")
        self.assertEqual(kinds[-1], "agent.cycle.completed")
        self.assertIn(gov.EVALUATED, kinds)
        self.assertIn(gov.BELOW, kinds)
        for event in events:
            self.assertIn(event["type"], oe.EVENT_TYPES)
            for key in ("event_id", "type", "family", "occurred_at", "repo", "actor", "source", "topic", "payload"):
                self.assertIn(key, event)
            self.assertEqual(event["topic"], "detroit.transit.ops.events")
            self.assertNotIn("verdict", event["payload"])
        below = next(event for event in events if event["type"] == gov.BELOW)
        self.assertEqual(below["source"], gov.BELOW_SOURCE)
        self.assertEqual(below["payload"]["signal"], "launch_more_agents")
        self.assertGreaterEqual(below["payload"]["consecutive_below"], 2)
        started = events[0]
        self.assertEqual(started["payload"]["role"], "runrate-monitor")
        self.assertEqual(started["payload"]["cost_class"], "operating")
        evaluated = next(event for event in events if event["type"] == gov.EVALUATED)
        self.assertEqual(evaluated["payload"]["control_signal"], "layer1")
        self.assertFalse(evaluated["payload"]["dashboard_used"])
        self.assertIn("actual_tokens_per_hour", evaluated["payload"]["build"])
        self.assertIn("required_tokens_per_hour", evaluated["payload"]["operating"])

    def test_command_targets_the_dispatcher_only(self) -> None:
        evaluation = evaluate([snapshot()], prior_events=[prior_below()])
        command = gov.dispatch_command(
            repo=REPO,
            items=evaluation.dispatch_items,
            source_id=evaluation.below_event_id,
            launch_cap=1,
        )
        self.assertEqual(command[:4], ["gh", "workflow", "run", "dispatcher.yml"])
        self.assertIn("trigger=governor", command)
        self.assertIn("dry_run=false", command)
        self.assertNotIn("api.cursor.com", " ".join(command))


class TestReplay(unittest.TestCase):
    def test_same_window_does_not_append_twice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ops-events.jsonl"
            state = Path(tmp) / "governor-state.json"
            events = Path(tmp) / "events.jsonl"
            events.write_text(json.dumps(snapshot()) + "\n" + json.dumps(usage("build", 10)) + "\n", encoding="utf-8")
            argv = [
                "--events",
                str(events),
                "--log-file",
                str(log),
                "--state-file",
                str(state),
                "--now",
                "2026-12-13T19:10:00+00:00",
                "--no-kafka",
                "--no-actuate",
                "--backlog",
                str(ROOT / "BACKLOG.md"),
            ]
            self.assertEqual(gov.main(argv), 0)
            self.assertEqual(gov.main(argv), 0)
            rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(sum(1 for row in rows if row["type"] == gov.EVALUATED), 1)
        self.assertIn("agent.cycle.started", [row["type"] for row in rows])
        self.assertIn("agent.cycle.completed", [row["type"] for row in rows])

    def test_replay_disposition(self) -> None:
        existing = {"payload": {"action_taken": "dispatch_dispatcher"}}
        self.assertEqual(gov.replay_disposition(None, None), "fresh")
        self.assertEqual(gov.replay_disposition(existing, {"dispatch_sent": False}), "dispatch_only")
        self.assertEqual(gov.replay_disposition(existing, {"dispatch_sent": True}), "already_done")
        self.assertEqual(
            gov.replay_disposition({"payload": {"action_taken": "none"}}, None),
            "already_done",
        )


class TestDryRun(unittest.TestCase):
    def test_dry_run_prints_verdict_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ops-events.jsonl"
            events = Path(tmp) / "in.jsonl"
            payload = [snapshot(), usage("build", 10), prior_below()]
            events.write_text("".join(json.dumps(row) + "\n" for row in payload), encoding="utf-8")
            code = gov.main(
                [
                    "--dry-run",
                    "--events",
                    str(events),
                    "--log-file",
                    str(log),
                    "--state-file",
                    str(Path(tmp) / "state.json"),
                    "--now",
                    "2026-12-13T19:10:00+00:00",
                    "--backlog",
                    str(ROOT / "BACKLOG.md"),
                    "--no-kafka",
                ]
            )
            self.assertEqual(code, 0)
            self.assertFalse(log.exists())


if __name__ == "__main__":
    unittest.main()
