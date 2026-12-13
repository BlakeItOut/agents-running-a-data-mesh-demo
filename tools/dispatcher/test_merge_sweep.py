#!/usr/bin/env python3
"""Behavior tests for the merge sweep. No network."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "dispatcher"))

import merge_sweep as ms  # noqa: E402

REPO = "BlakeItOut/agents-running-a-data-mesh-demo"


def pull(**kwargs: object) -> ms.PullView:
    base: dict[str, object] = dict(
        number=90,
        title="Define Detroit Transit Live",
        url="https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/90",
        base_ref="main",
        head_ref="cursor/transit-live",
        head_sha="abc123",
        draft=False,
        merge_state="CLEAN",
        mergeable="MERGEABLE",
        auto_merge=False,
        author_login="BlakeItOut",
        author_type="User",
        labels=frozenset(),
        gate_conclusion="SUCCESS",
        gate_sha="abc123",
        gate_url="https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/1",
        failure_run_ids=frozenset(),
        body="",
    )
    base.update(kwargs)
    return ms.PullView(**base)  # type: ignore[arg-type]


def policy(**kwargs: object) -> ms.Policy:
    base: dict[str, object] = dict(
        budget=0.01,
        rate=0.0,
        pause_issue=False,
        reauthorized=False,
        sentinel=False,
        self_prs=frozenset(),
        self_head_sha="",
        self_head_ref="",
        close_prs=frozenset(),
        gate_required=False,
    )
    base.update(kwargs)
    return ms.Policy(**base)  # type: ignore[arg-type]


class Boom(ms.Actuator):
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.head = "abc123"
        self.merge_ok = True
        self.landing = "def456"

    def head_sha(self, number: int) -> str:
        self.calls.append(f"head:{number}")
        return self.head

    def squash_merge(self, number: int, sha: str, title: str) -> tuple[bool, str, str]:
        self.calls.append(f"merge:{number}:{sha}")
        if not self.merge_ok:
            return False, "", "rejected"
        return True, self.landing, ""

    def enable_auto_merge(self, number: int) -> tuple[bool, str]:
        self.calls.append(f"enable:{number}")
        return True, ""

    def disable_auto_merge(self, number: int) -> None:
        self.calls.append(f"disable:{number}")


class TestDecide(unittest.TestCase):
    def test_green_agent_pr_enables_auto_merge(self) -> None:
        decision = ms.decide(pull(), policy())
        self.assertEqual(decision.outcome, "enable_auto_merge")
        self.assertEqual(decision.reason, "agent_pr_auto_merge")

    def test_green_non_agent_pr_still_merges(self) -> None:
        decision = ms.decide(pull(head_ref="blake/notes"), policy())
        self.assertEqual(decision.outcome, "merge")
        self.assertEqual(decision.reason, "earned")

    def test_already_armed_clean_pr_merges(self) -> None:
        decision = ms.decide(pull(auto_merge=True), policy())
        self.assertEqual(decision.outcome, "merge")
        self.assertEqual(decision.reason, "earned")

    def test_draft_waits(self) -> None:
        decision = ms.decide(pull(draft=True), policy())
        self.assertEqual(decision.reason, "draft")

    def test_head_moved_does_not_merge(self) -> None:
        decision = ms.decide(pull(gate_sha="old"), policy())
        self.assertEqual(decision.outcome, "skip")
        self.assertEqual(decision.reason, "head_moved")

    def test_dirty_green_agent_pr_still_gets_the_switch(self) -> None:
        decision = ms.decide(pull(merge_state="DIRTY", mergeable="CONFLICTING"), policy())
        self.assertEqual(decision.outcome, "enable_auto_merge")
        self.assertEqual(decision.reason, "agent_pr_auto_merge")

    def test_unstable_green_agent_pr_is_not_armed(self) -> None:
        decision = ms.decide(pull(merge_state="UNSTABLE", mergeable="MERGEABLE"), policy())
        self.assertEqual(decision.outcome, "skip")
        self.assertEqual(decision.reason, "not_clean")
        self.assertEqual(decision.detail, "UNSTABLE")

    def test_unknown_merge_state_waits(self) -> None:
        decision = ms.decide(pull(merge_state="UNKNOWN", mergeable="UNKNOWN"), policy())
        self.assertEqual(decision.reason, "merge_state_unknown")

    def test_gate_missing_waits(self) -> None:
        decision = ms.decide(pull(gate_conclusion=None, gate_sha=None), policy())
        self.assertEqual(decision.reason, "gate_not_success")
        self.assertEqual(decision.detail, "auto_merge_after_gate_on_head")

    def test_clean_agent_pr_is_not_armed_before_the_gate(self) -> None:
        decision = ms.decide(pull(gate_conclusion="PENDING", gate_sha="abc123"), policy(gate_required=False))
        self.assertNotEqual(decision.outcome, "enable_auto_merge")
        self.assertEqual(decision.reason, "gate_not_success")

    def test_blocked_agent_pr_is_armed_before_the_gate_finishes(self) -> None:
        blocked = pull(merge_state="BLOCKED", mergeable="MERGEABLE", gate_conclusion="PENDING", gate_sha="abc123")
        armed = ms.decide(blocked, policy(gate_required=False))
        self.assertEqual(armed.outcome, "enable_auto_merge")
        self.assertEqual(armed.reason, "agent_pr_auto_merge")

    def test_blocked_human_pr_is_not_armed(self) -> None:
        decision = ms.decide(
            pull(
                head_ref="blake/notes",
                merge_state="BLOCKED",
                mergeable="MERGEABLE",
                gate_conclusion=None,
                gate_sha=None,
            ),
            policy(),
        )
        self.assertEqual(decision.outcome, "skip")
        self.assertEqual(decision.reason, "gate_not_success")

    def test_two_failures_block_a_green_pr(self) -> None:
        decision = ms.decide(pull(labels=frozenset({"cycle-escalated"}), auto_merge=True), policy())
        self.assertEqual(decision.reason, "two_gate_failures")
        self.assertEqual(decision.detail, "disable_auto_merge")

    def test_two_distinct_failure_runs_block(self) -> None:
        decision = ms.decide(pull(failure_run_ids=frozenset({"1", "2"})), policy())
        self.assertEqual(decision.reason, "two_gate_failures")

    def test_self_pr_is_not_merged(self) -> None:
        by_number = ms.decide(pull(), policy(self_prs=frozenset({90})))
        by_sha = ms.decide(pull(), policy(self_head_sha="abc123"))
        by_ref = ms.decide(pull(), policy(self_head_ref="cursor/transit-live"))
        self.assertEqual(by_number.reason, "self_pr")
        self.assertEqual(by_sha.reason, "self_pr")
        self.assertEqual(by_ref.reason, "self_pr")

    def test_backlog_close_and_foreign_base_wait(self) -> None:
        closed = ms.decide(pull(), policy(close_prs=frozenset({90})))
        stacked = ms.decide(pull(base_ref="feature"), policy())
        self.assertEqual(closed.reason, "backlog_marked_close")
        self.assertEqual(stacked.reason, "base_not_default")

    def test_rate_over_budget_halts_every_pr(self) -> None:
        decision = ms.decide(pull(), policy(rate=0.02, budget=0.01))
        self.assertEqual(decision.outcome, "skip")
        self.assertEqual(decision.reason, "revert_rate_budget")

    def test_unknown_rate_halts_and_reauth_does_not_waive_it(self) -> None:
        decision = ms.decide(pull(), policy(rate=None, reauthorized=True))
        self.assertEqual(decision.reason, "revert_rate_unknown")

    def test_reauthorization_overrides_a_measured_breach(self) -> None:
        decision = ms.decide(pull(), policy(rate=0.05, reauthorized=True))
        self.assertEqual(decision.outcome, "enable_auto_merge")

    def test_open_pause_issue_halts_even_when_the_rate_is_under(self) -> None:
        decision = ms.decide(pull(), policy(rate=0.0, pause_issue=True))
        self.assertEqual(decision.reason, "auto_merge_paused")


class TestApplyAndEvents(unittest.TestCase):
    def test_dry_run_does_not_call_github(self) -> None:
        actuator = Boom()
        earned = ms.decide(pull(), policy())
        armed = ms.decide(
            pull(number=91, merge_state="BLOCKED", gate_conclusion="PENDING", gate_sha="abc123"),
            policy(gate_required=True),
        )
        tripped = ms.decide(pull(number=92, labels=frozenset({"cycle-escalated"}), auto_merge=True), policy())
        for decision in (earned, armed, tripped):
            ms.apply_decision(decision, actuator, dry_run=True)
        self.assertEqual(actuator.calls, [])

    def test_live_merge_rechecks_the_head(self) -> None:
        actuator = Boom()
        actuator.head = "moved"
        landed = pull(head_ref="blake/notes")
        decision = ms.apply_decision(ms.decide(landed, policy()), actuator, dry_run=False)
        self.assertEqual(decision.reason, "head_moved")
        self.assertEqual(actuator.calls, ["head:90"])

    def test_live_merge_uses_the_pinned_sha(self) -> None:
        actuator = Boom()
        decision = ms.apply_decision(ms.decide(pull(head_ref="blake/notes"), policy()), actuator, dry_run=False)
        self.assertEqual(decision.outcome, "merge")
        self.assertEqual(decision.landing_sha, "def456")
        self.assertEqual(actuator.calls, ["head:90", "merge:90:abc123"])

    def test_pause_events_and_merge_contract(self) -> None:
        rows = [(pull(), ms.decide(pull(), policy(rate=0.2)))]
        events = ms.events_for(
            rows,
            policy(rate=0.2),
            repo=REPO,
            trigger="schedule",
            dry_run=True,
            evidence_url="https://example.test/run",
            run_id="t",
        )
        types = [event["type"] for event in events]
        self.assertIn("github.merge.paused", types)
        self.assertIn("agent.cycle.escalated", types)
        self.assertIn("agent.cycle.started", types)
        self.assertIn("agent.cycle.completed", types)
        self.assertNotIn("github.pr.merged", types)
        paused = next(event for event in events if event["type"] == "github.merge.paused")
        self.assertEqual(paused["payload"]["reason"], "revert_rate_budget")
        self.assertEqual(paused["topic"], "detroit.transit.ops.events")
        self.assertTrue(paused["payload"]["dry_run"])
        escalated = next(event for event in events if event["type"] == "agent.cycle.escalated")
        self.assertEqual(escalated["payload"]["reason"], "revert_rate_budget")

    def test_earned_merge_event_matches_pr76_fields(self) -> None:
        landed = pull(head_ref="blake/notes")
        decision = ms.decide(landed, policy())
        events = ms.events_for(
            [(landed, decision)],
            policy(),
            repo=REPO,
            trigger="merge_sweep",
            dry_run=True,
            evidence_url="",
            run_id="t",
        )
        merged = next(event for event in events if event["type"] == "github.pr.merged")
        payload = merged["payload"]
        for key in ("sha", "subject", "kind", "is_revert_landing", "automated", "gate_run_url"):
            self.assertIn(key, payload)
        self.assertEqual(payload["kind"], "squash")
        self.assertTrue(payload["automated"])
        self.assertFalse(payload["is_revert_landing"])
        self.assertTrue(payload["dry_run"])
        self.assertFalse(payload["performed"])
        self.assertEqual(merged["pr_number"], 90)

    def test_summary_names_would_merge(self) -> None:
        text = ms.render_summary(
            [(pull(), ms.decide(pull(), policy()))],
            policy(),
            trigger="merge_sweep",
            dry_run=True,
            gate_required=False,
        )
        self.assertIn("would_enable_auto_merge", text)
        self.assertIn("#90", text)
        self.assertIn("0.0100", text)

    def test_pick_gate_requires_the_current_head(self) -> None:
        contexts = [
            {
                "__typename": "CheckRun",
                "name": "verify-gate",
                "conclusion": "SUCCESS",
                "detailsUrl": "https://example.test/old",
                "checkSuite": {
                    "commit": {"oid": "old"},
                    "workflowRun": {"workflow": {"name": "verify-gate"}},
                },
            },
            {
                "__typename": "CheckRun",
                "name": "verify-gate",
                "conclusion": "SUCCESS",
                "detailsUrl": "https://example.test/new",
                "checkSuite": {
                    "commit": {"oid": "new"},
                    "workflowRun": {"workflow": {"name": "verify-gate"}},
                },
            },
        ]
        conclusion, sha, url = ms.pick_gate(contexts, "new")
        self.assertEqual((conclusion, sha, url), ("SUCCESS", "new", "https://example.test/new"))
        stale = ms.pick_gate(contexts[:1], "new")
        self.assertEqual(stale[1], "old")

    def test_cli_dry_run_without_github_does_not_merge(self) -> None:
        env = os.environ.copy()
        env.pop("CURSOR_API_KEY", None)
        env.pop("GITHUB_EVENT_NAME", None)
        env.pop("GITHUB_HEAD_REF", None)
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ops-events.jsonl"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "dispatcher" / "dispatch.py"),
                    "--dry-run",
                    "--trigger",
                    "merge_sweep",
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
            self.assertIn("Merge sweep", proc.stdout)
            self.assertIn("github_unavailable", proc.stdout)
            body = log.read_text(encoding="utf-8")
            self.assertIn("agent.cycle.started", body)
            self.assertNotIn("github.pr.merged", body)
            for line in body.splitlines():
                event = json.loads(line)
                self.assertTrue(event["payload"].get("dry_run"))


if __name__ == "__main__":
    unittest.main()
