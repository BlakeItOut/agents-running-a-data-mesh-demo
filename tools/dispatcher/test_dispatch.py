#!/usr/bin/env python3
"""Unit tests for the event-driven dispatcher. No network."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "dispatcher"))

import dispatch as d  # noqa: E402

NOW = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)
REPO = "BlakeItOut/agents-running-a-data-mesh-demo"


def envelope(**kwargs: object) -> d.Envelope:
    base = dict(
        hours_to_deadline=14.0,
        build_exhausted=False,
        operating_overrun=False,
        reservoir_known=False,
        build_envelope_tokens=1000.0,
        operating_reserve_tokens=100.0,
    )
    base.update(kwargs)
    return d.Envelope(**base)  # type: ignore[arg-type]


def make_ctx(**kwargs: object) -> d.Context:
    backlog = (ROOT / "BACKLOG.md").read_text(encoding="utf-8")
    steering = (ROOT / "STEERING.md").read_text(encoding="utf-8")
    ctx = d.Context(
        repo=REPO,
        now=NOW,
        items=d.parse_backlog(backlog),
        revert_budget=d.parse_revert_budget(steering),
        revert_rate=0.0,
        paused=False,
        envelope=envelope(),
        github_ok=True,
    )
    for key, value in kwargs.items():
        setattr(ctx, key, value)
    return ctx


class TestBacklog(unittest.TestCase):
    def test_real_backlog_skips_human_and_done(self) -> None:
        items = d.parse_backlog((ROOT / "BACKLOG.md").read_text(encoding="utf-8"))
        launchable = [item for item in items if item.launchable]
        self.assertTrue(launchable)
        self.assertIn("One-screen UI", launchable[0].title)
        self.assertEqual(launchable[0].number, 3)
        shipped = [item for item in items if "Streaming Agent shipped" in item.title]
        self.assertEqual(len(shipped), 1)
        self.assertTrue(shipped[0].verified_done)
        self.assertFalse(shipped[0].launchable)
        self.assertTrue(all("HUMAN" not in item.text for item in launchable))
        self.assertTrue(all(not item.verified_done for item in launchable))
        self.assertNotIn("done", {item.section.lower() for item in items})

    def test_revert_budget_from_steering(self) -> None:
        text = (ROOT / "STEERING.md").read_text(encoding="utf-8")
        self.assertEqual(d.parse_revert_budget(text), 0.10)

    def test_swarm_and_human_not_launchable(self) -> None:
        text = "\n".join(
            [
                "## Open",
                "1. **HUMAN: write the paragraph** — mode: `shipping`",
                "2. **Parallel bakeoff** — mode: `arena`",
                "3. **Ship the poller** — mode: `feature`",
            ]
        )
        items = d.parse_backlog(text)
        self.assertEqual([item.number for item in items if item.launchable], [3])

    def test_verify_done_is_not_launchable(self) -> None:
        text = "\n".join(
            [
                "## Open",
                "1. **Agent shipped** — mode: `feature`",
                "   **Verify:** done for the agent.",
                "2. **HUMAN: screenshot** — mode: `shipping`",
                "   **Verify:** public image URL.",
                "3. **One-screen UI** — mode: `feature`",
                "   **Verify:** app loads.",
                "4. **Still open** — mode: `feature`",
                "   **Verify:** not done until the topic exists.",
            ]
        )
        items = d.parse_backlog(text)
        self.assertEqual([item.number for item in items if item.launchable], [3, 4])
        self.assertTrue(items[0].verified_done)
        self.assertFalse(items[3].verified_done)


class TestGates(unittest.TestCase):
    def test_merge_launches_next_item(self) -> None:
        ctx = make_ctx(merged_pr_number=76, merged_pr_title="ops backbone")
        actions = d.plan_actions("pr_merged", ctx)
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0].kind, "launched")
        self.assertEqual(actions[0].role, "builder")
        self.assertEqual(actions[0].cost_class, "build")
        self.assertEqual(actions[0].starting_ref, "main")
        self.assertIn("One-screen UI", actions[0].prompt)
        self.assertNotIn("Streaming Agent shipped", actions[0].prompt)
        self.assertNotIn("CURSOR_API_KEY", actions[0].prompt)

    def test_revert_pause_skips_launch(self) -> None:
        ctx = make_ctx(paused=True, revert_rate=0.2)
        actions = d.plan_actions("pr_merged", ctx)
        self.assertEqual(actions[0].kind, "skipped")
        self.assertEqual(actions[0].reason, "revert_rate_budget")

    def test_build_envelope_blocks_builder_not_fixer(self) -> None:
        ctx = make_ctx(envelope=envelope(build_exhausted=True, reservoir_known=True, build_envelope_tokens=0))
        merged = d.plan_actions("pr_merged", ctx)
        self.assertEqual(merged[0].reason, "build_envelope_exhausted")
        ctx.gate = {
            "conclusion": "failure",
            "run_id": "55",
            "event": "pull_request",
            "head_branch": "cursor/fix-gate",
            "head_ref": "cursor/fix-gate",
            "pr_number": 80,
            "pr_title": "enrich",
            "pr_url": "https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/80",
            "comments": [],
            "labels": [],
            "failing_checks": ["verify-gate"],
        }
        fixer = d.plan_actions("gate_failed", ctx)
        self.assertEqual(fixer[0].kind, "launched")
        self.assertEqual(fixer[0].role, "gate-fixer")
        self.assertEqual(fixer[0].cost_class, "operating")

    def test_two_failures_escalate_instead_of_fixer(self) -> None:
        ctx = make_ctx()
        ctx.gate = {
            "conclusion": "failure",
            "run_id": "99",
            "event": "pull_request",
            "head_branch": "cursor/fix-gate",
            "head_ref": "cursor/fix-gate",
            "pr_number": 80,
            "pr_title": "enrich",
            "pr_url": "https://github.com/example/pull/80",
            "comments": ["<!-- build-event:github.gate.failed run:50 -->"],
            "labels": ["gate-failed"],
            "failing_checks": ["verify-gate"],
        }
        actions = d.plan_actions("gate_failed", ctx)
        self.assertEqual(actions[0].kind, "escalated")
        self.assertEqual(actions[0].reason, "two_gate_failures")
        self.assertIn("failed verify-gate twice", actions[0].issue_title)
        self.assertEqual(actions[0].prompt, "")

    def test_second_failure_with_open_issue_does_not_relaunch(self) -> None:
        ctx = make_ctx(issue_titles={d.oe.escalation_issue_title(80)})
        ctx.gate = {
            "conclusion": "failure",
            "run_id": "100",
            "event": "pull_request",
            "head_ref": "cursor/fix-gate",
            "head_branch": "cursor/fix-gate",
            "pr_number": 80,
            "comments": ["<!-- build-event:github.gate.failed run:50 -->"],
            "labels": ["cycle-escalated"],
            "failing_checks": [],
        }
        actions = d.plan_actions("gate_failed", ctx)
        self.assertEqual(actions[0].kind, "skipped")
        self.assertEqual(actions[0].reason, "already_escalated")

    def test_red_main_is_not_a_fixer_launch(self) -> None:
        ctx = make_ctx()
        ctx.gate = {
            "conclusion": "failure",
            "run_id": "7",
            "event": "push",
            "head_branch": "main",
            "pr_number": None,
            "comments": [],
            "labels": [],
        }
        actions = d.plan_actions("gate_failed", ctx)
        self.assertEqual(actions[0].reason, "red_main_owned_by_revert_system")

    def test_outside_window_skips_schedule(self) -> None:
        ctx = make_ctx(envelope=envelope(hours_to_deadline=0))
        actions = d.plan_actions("schedule", ctx)
        self.assertEqual(actions[0].reason, "outside_build_window")

    def test_runrate_below_target_launches_builder(self) -> None:
        event = d.oe.make_event(
            "billing.runrate_below_target",
            repo=REPO,
            actor="billing",
            payload={"variance_pct": -0.4, "signal": "launch_more_agents"},
            event_id="below-1",
            occurred_at="2026-12-13T17:00:00.000Z",
        )
        ctx = make_ctx(events=[event], github_ok=True, open_prs=[])
        actions = d.plan_actions("schedule", ctx)
        launches = [action for action in actions if action.kind == "launched"]
        self.assertEqual(len(launches), 1)
        self.assertEqual(launches[0].reason, "runrate_below_target")
        self.assertEqual(launches[0].cost_class, "build")

    def test_governor_trigger_launches_the_named_backlog_item(self) -> None:
        ctx = make_ctx(envelope=envelope(reservoir_known=True, build_envelope_tokens=1000))
        keys = [item.key for item in ctx.items if item.launchable]
        actions = d.plan_actions(
            "governor",
            ctx,
            governor_items=keys[:2],
            governor_launch_cap=1,
            governor_source="runrate-below-governor-eval-20261213T1900",
        )
        launches = [action for action in actions if action.kind == "launched"]
        self.assertEqual(len(launches), 1)
        self.assertEqual(launches[0].reason, "runrate_below_target")
        self.assertEqual(launches[0].trigger, "governor")
        self.assertEqual(launches[0].cost_class, "build")
        self.assertEqual(launches[0].backlog_item, keys[0])
        self.assertNotIn("api.cursor.com", launches[0].idempotency_key)

    def test_governor_holds_build_when_envelope_is_exhausted(self) -> None:
        ctx = make_ctx(envelope=envelope(build_exhausted=True, reservoir_known=True, build_envelope_tokens=0))
        actions = d.plan_actions(
            "governor",
            ctx,
            governor_items=["backlog-1-example"],
            governor_source="runrate-below-governor-eval-x",
        )
        self.assertEqual(actions[0].kind, "skipped")
        self.assertEqual(actions[0].reason, "build_envelope_exhausted")

    def test_schedule_does_not_relaunch_a_governor_signal(self) -> None:
        event = d.oe.make_event(
            "billing.runrate_below_target",
            repo=REPO,
            actor="run-rate-governor",
            source="run-rate-governor.escalation",
            payload={"variance_pct": -0.4, "signal": "launch_more_agents"},
            event_id="runrate-below-governor-eval-20261213T1900",
            occurred_at="2026-12-13T19:00:00.000Z",
        )
        ctx = make_ctx(events=[event], github_ok=True, open_prs=[])
        actions = d.plan_actions("schedule", ctx)
        self.assertFalse(any(action.reason == "runrate_below_target" for action in actions))

    def test_positive_governor_evaluation_clears_below_target(self) -> None:
        below = d.oe.make_event(
            "billing.runrate_below_target",
            repo=REPO,
            actor="billing",
            payload={"variance_pct": -0.4},
            event_id="below-1",
            occurred_at="2026-12-13T16:00:00.000Z",
        )
        cleared = d.oe.make_event(
            "billing.runrate_evaluated",
            repo=REPO,
            actor="run-rate-governor",
            payload={"variance_pct": 0.1, "governor_verdict": "on_glide"},
            event_id="governor-eval-late",
            occurred_at="2026-12-13T19:00:00.000Z",
        )
        self.assertIsNone(d.active_below_target([below, cleared]))

    def test_runrate_cleared_by_later_positive_variance(self) -> None:
        below = d.oe.make_event(
            "billing.runrate_below_target",
            repo=REPO,
            actor="billing",
            payload={"variance_pct": -0.2},
            event_id="below-1",
            occurred_at="2026-12-13T16:00:00.000Z",
        )
        recovered = d.oe.make_event(
            "billing.runrate",
            repo=REPO,
            actor="billing",
            payload={"variance_pct": 0.1, "build_envelope_exhausted": False, "hours_to_deadline": 10},
            event_id="rr-2",
            occurred_at="2026-12-13T17:00:00.000Z",
        )
        self.assertIsNone(d.active_below_target([below, recovered]))

    def test_idle_green_pr_launches_fleet(self) -> None:
        updated = (NOW - timedelta(minutes=45)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        ctx = make_ctx(
            open_prs=[
                {
                    "number": 81,
                    "title": "ODPS contracts",
                    "updatedAt": updated,
                    "headRefName": "cursor/odps",
                    "isDraft": False,
                    "autoMergeRequest": None,
                    "labels": [],
                    "comment_bodies": [],
                    "url": "https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/81",
                    "statusCheckRollup": [
                        {"name": "verify-gate", "conclusion": "SUCCESS"},
                        {"name": "lint", "conclusion": "SUCCESS"},
                    ],
                }
            ]
        )
        actions = d.plan_actions("schedule", ctx)
        launches = [action for action in actions if action.kind == "launched" and action.role == "fleet"]
        self.assertEqual(len(launches), 1)
        self.assertEqual(launches[0].starting_ref, "cursor/odps")
        self.assertLess((NOW - d.parse_time(updated)).total_seconds(), 60 * 60)

    def test_backlog_close_list_is_not_merged(self) -> None:
        numbers = d.prs_marked_close((ROOT / "BACKLOG.md").read_text(encoding="utf-8"))
        self.assertIn(51, numbers)
        self.assertIn(49, numbers)
        updated = (NOW - timedelta(minutes=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ctx = make_ctx(
            close_pr_numbers=numbers,
            open_prs=[
                {
                    "number": 51,
                    "title": "superseded bookkeeping",
                    "updatedAt": updated,
                    "headRefName": "cursor/old",
                    "isDraft": False,
                    "autoMergeRequest": None,
                    "labels": [],
                    "comment_bodies": [],
                    "statusCheckRollup": [{"name": "verify-gate", "conclusion": "SUCCESS"}],
                }
            ],
        )
        actions = d.plan_actions("schedule", ctx)
        self.assertTrue(any(action.reason == "backlog_marked_close" for action in actions))
        self.assertFalse(any(action.kind == "launched" and action.pr_number == 51 for action in actions))

    def test_green_check_requires_verify_gate(self) -> None:
        self.assertFalse(
            d.is_green({"isDraft": False, "statusCheckRollup": [{"name": "lint", "conclusion": "SUCCESS"}]})
        )
        self.assertFalse(
            d.is_green(
                {
                    "isDraft": False,
                    "statusCheckRollup": [
                        {"name": "verify-gate", "conclusion": "SUCCESS"},
                        {"name": "lint", "conclusion": "FAILURE"},
                    ],
                }
            )
        )


class TestApiAndEvents(unittest.TestCase):
    def test_dry_run_does_not_call_api(self) -> None:
        ctx = make_ctx()
        actions = d.plan_actions("pr_merged", ctx)

        def opener(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("API was called")

        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ops-events.jsonl"
            _final, soft = d.execute(
                actions,
                repo=REPO,
                api_key="secret-value",
                dry_run=True,
                log_path=log,
                client=None,
                opener=opener,
            )
            self.assertIsNone(soft)
            body = log.read_text(encoding="utf-8")
            self.assertNotIn("secret-value", body)
            event = json.loads(body.splitlines()[0])
            self.assertEqual(event["type"], "agent.dispatcher.launched")
            self.assertEqual(event["family"], "agent")
            self.assertEqual(event["topic"], "detroit.transit.ops.events")
            self.assertTrue(event["payload"]["dry_run"])
            self.assertEqual(event["payload"]["decision"], "launched")

    def test_missing_key_is_one_fail_soft_line(self) -> None:
        env = os.environ.copy()
        env["CURSOR_API_KEY"] = ""
        env.pop("GITHUB_EVENT_NAME", None)
        env.pop("GITHUB_EVENT_PATH", None)
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ops-events.jsonl"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "dispatcher" / "dispatch.py"),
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
            self.assertEqual(proc.stdout.strip(), d.SOFT_LINE)
            self.assertEqual(proc.stdout.count(d.SOFT_LINE), 1)
            event = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(event["type"], "agent.dispatcher.skipped")
        self.assertEqual(event["payload"]["reason"], "missing_cursor_api_key")
        self.assertFalse(event["payload"]["dry_run"])

    def test_cli_dry_run_against_repo(self) -> None:
        env = os.environ.copy()
        env.pop("CURSOR_API_KEY", None)
        env.pop("GITHUB_EVENT_NAME", None)
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ops-events.jsonl"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "dispatcher" / "dispatch.py"),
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
            self.assertIn("DRY-RUN:", proc.stdout)
            self.assertIn("(not called)", proc.stdout)
            self.assertIn("agent.dispatcher.launched", log.read_text(encoding="utf-8"))

    def test_workflow_yaml_declares_triggers(self) -> None:
        text = (ROOT / ".github" / "workflows" / "dispatcher.yml").read_text(encoding="utf-8")
        for snippet in (
            "pull_request:",
            "types: [closed]",
            "workflow_run:",
            'workflows: ["verify-gate"]',
            'cron: "*/15 * * * *"',
            "workflow_dispatch:",
            "CURSOR_API_KEY",
            "tools/dispatcher/dispatch.py",
            "--dry-run",
            "--hydrate",
        ):
            self.assertIn(snippet, text)


if __name__ == "__main__":
    unittest.main()
