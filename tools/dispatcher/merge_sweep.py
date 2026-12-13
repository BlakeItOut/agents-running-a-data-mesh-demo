#!/usr/bin/env python3
"""Merge sweep for the dispatcher. One actuator, not a second workflow.

Decides which open PRs the Actions token may squash-merge, which agent PRs
may be armed with native auto-merge, and when the revert-rate budget halts
the sweep. `decide` is pure. GitHub calls live in `GhActuator` and are skipped
for merge and arm side effects when dry_run is set.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))

import ops_events as oe  # noqa: E402

MERGE_METHOD = "squash"
GATE_JOB = "verify-gate"
GATE_WORKFLOW = "verify-gate"
DEFAULT_BRANCH = "main"
REAUTH_LABEL = "auto-merge-reauthorized"
TWO_FAIL_LABEL = "cycle-escalated"
ACTOR = "dispatcher"
SOURCE = "dispatcher-merge-sweep"
TOPIC = oe.OPS_TOPIC

FAIL_COMMENT_RE = re.compile(r"build-event:github\.gate\.failed run:(\d+)")
RUN_IN_EVENT_RE = re.compile(r"github-gate-failed-\d+-(\d+)")

OPEN_PRS_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(states: OPEN, first: 50, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        title
        url
        isDraft
        baseRefName
        headRefName
        headRefOid
        mergeable
        mergeStateStatus
        body
        author { login __typename }
        autoMergeRequest { enabledAt }
        labels(first: 30) { nodes { name } }
        comments(last: 40) { nodes { body } }
        commits(last: 1) {
          nodes {
            commit {
              statusCheckRollup {
                contexts(first: 100) {
                  nodes {
                    __typename
                    ... on CheckRun {
                      name
                      conclusion
                      detailsUrl
                      checkSuite {
                        commit { oid }
                        workflowRun { workflow { name } }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}
"""

ENABLE_AUTO_MERGE = """
mutation($id: ID!) {
  enablePullRequestAutoMerge(input: {pullRequestId: $id, mergeMethod: SQUASH}) {
    pullRequest { number }
  }
}
"""


@dataclass(frozen=True)
class PullView:
    number: int
    title: str
    url: str
    base_ref: str
    head_ref: str
    head_sha: str
    draft: bool
    merge_state: str
    mergeable: str
    auto_merge: bool
    author_login: str
    author_type: str
    labels: frozenset[str]
    gate_conclusion: str | None
    gate_sha: str | None
    gate_url: str
    failure_run_ids: frozenset[str]
    body: str


@dataclass(frozen=True)
class Policy:
    """Safety inputs for one sweep. rate is the rolling 7-day revert rate."""

    budget: float
    rate: float | None
    pause_issue: bool
    reauthorized: bool
    sentinel: bool
    self_prs: frozenset[int]
    self_head_sha: str
    self_head_ref: str
    close_prs: frozenset[int]
    gate_required: bool | None

    @property
    def halt_reason(self) -> str | None:
        """None when the sweep may merge. An unknown rate fails closed."""
        if self.rate is None:
            return "revert_rate_unknown"
        if self.reauthorized:
            return None
        if self.rate > self.budget:
            return "revert_rate_budget"
        if self.pause_issue or self.sentinel:
            return "auto_merge_paused"
        return None


@dataclass(frozen=True)
class Decision:
    number: int
    outcome: str  # merge | enable_auto_merge | skip
    reason: str
    head_sha: str
    title: str
    url: str
    head_ref: str = ""
    gate_url: str = ""
    gate_sha: str = ""
    detail: str = ""
    landing_sha: str = ""


def is_agent_pr(pr: PullView) -> bool:
    """Agent PRs are bot-authored, cursor/automation branches, or dispatcher-marked."""
    login = pr.author_login.lower()
    if pr.author_type.lower() == "bot" or login.endswith("[bot]"):
        return True
    ref = pr.head_ref.lower()
    if ref.startswith(("cursor/", "dependabot/", "renovate/", "automated-revert/")):
        return True
    return "dispatcher-item:" in pr.body


def is_revert_landing(title: str, head_ref: str) -> bool:
    if title.lstrip().lower().startswith("revert"):
        return True
    ref = head_ref.lower()
    return ref.startswith("automated-revert/") or ref.startswith("revert-")


def _skip(pr: PullView, reason: str, detail: str = "") -> Decision:
    return Decision(
        number=pr.number,
        outcome="skip",
        reason=reason,
        head_sha=pr.head_sha,
        title=pr.title,
        url=pr.url,
        head_ref=pr.head_ref,
        gate_url=pr.gate_url,
        gate_sha=pr.gate_sha or "",
        detail=detail,
    )


def _gate_on_head(pr: PullView) -> bool:
    return (
        (pr.gate_conclusion or "").upper() == "SUCCESS"
        and bool(pr.gate_sha)
        and pr.gate_sha == pr.head_sha
    )


def _head_moved(pr: PullView) -> bool:
    return (
        (pr.gate_conclusion or "").upper() == "SUCCESS"
        and bool(pr.gate_sha)
        and pr.gate_sha != pr.head_sha
    )


def _clean(pr: PullView) -> bool:
    return pr.merge_state == "CLEAN" and pr.mergeable == "MERGEABLE"


def _blocked_for_arming(pr: PullView) -> bool:
    """BLOCKED means GitHub is already holding the PR, so arming waits for checks."""
    return pr.merge_state == "BLOCKED" and pr.mergeable != "CONFLICTING"


def _switch_ready(pr: PullView) -> bool:
    """Known merge state, and no failing check on this head.

    UNSTABLE is a failing check (required or not). The sweep does not arm it.
    UNKNOWN is unread, so it is not armed. DIRTY is a conflict: the switch may
    still be turned on so GitHub can land the PR once the conflict is gone.
    """
    if pr.merge_state in {"", "UNKNOWN", "UNSTABLE", "DRAFT"}:
        return False
    if pr.mergeable in {"", "UNKNOWN"}:
        return False
    return True


def _wait_reason(pr: PullView) -> tuple[str, str]:
    if _head_moved(pr):
        return "head_moved", pr.gate_sha or ""
    conclusion = (pr.gate_conclusion or "").upper()
    if conclusion == "SUCCESS" and not pr.gate_sha:
        return "gate_sha_unknown", "absent"
    if not _gate_on_head(pr):
        return "gate_not_success", conclusion or "absent"
    if pr.mergeable == "CONFLICTING" or pr.merge_state == "DIRTY":
        return "conflicting", pr.merge_state or pr.mergeable
    if pr.merge_state in {"", "UNKNOWN"} or pr.mergeable in {"", "UNKNOWN"}:
        return "merge_state_unknown", pr.merge_state or pr.mergeable or "unknown"
    return "not_clean", pr.merge_state or pr.mergeable


def two_failures(pr: PullView) -> bool:
    if TWO_FAIL_LABEL in pr.labels:
        return True
    return len(pr.failure_run_ids) >= 2


def decide(pr: PullView, policy: Policy) -> Decision:
    """One outcome per PR. Halt wins, then self-protection, then the earn rules."""
    halt = policy.halt_reason
    if halt:
        return _skip(pr, halt, "sweep_halted")
    if pr.number in policy.self_prs:
        return _skip(pr, "self_pr", "number")
    if policy.self_head_sha and pr.head_sha == policy.self_head_sha:
        return _skip(pr, "self_pr", "head_sha")
    if policy.self_head_ref and pr.head_ref == policy.self_head_ref:
        return _skip(pr, "self_pr", "head_ref")
    if pr.draft or pr.merge_state == "DRAFT":
        return _skip(pr, "draft")
    if pr.base_ref and pr.base_ref != DEFAULT_BRANCH:
        return _skip(pr, "base_not_default", pr.base_ref)
    if pr.number in policy.close_prs:
        return _skip(pr, "backlog_marked_close")
    if two_failures(pr):
        detail = "disable_auto_merge" if pr.auto_merge else ""
        return _skip(pr, "two_gate_failures", detail)
    # Every cycle turns the switch on for an agent PR whose verify-gate
    # succeeded on this head. Leaving it off is how a green fleet stalls.
    # UNSTABLE stays off: a check on that head failed.
    if is_agent_pr(pr) and not pr.auto_merge and _gate_on_head(pr) and _switch_ready(pr):
        return Decision(
            number=pr.number,
            outcome="enable_auto_merge",
            reason="agent_pr_auto_merge",
            head_sha=pr.head_sha,
            title=pr.title,
            url=pr.url,
            head_ref=pr.head_ref,
            gate_url=pr.gate_url,
            gate_sha=pr.gate_sha or "",
            detail=pr.merge_state,
        )
    if _gate_on_head(pr) and _clean(pr):
        return Decision(
            number=pr.number,
            outcome="merge",
            reason="earned",
            head_sha=pr.head_sha,
            title=pr.title,
            url=pr.url,
            head_ref=pr.head_ref,
            gate_url=pr.gate_url,
            gate_sha=pr.gate_sha or "",
            detail=pr.merge_state,
        )
    # Arm a BLOCKED agent PR before the gate finishes so GitHub lands it when
    # the required check passes. A CLEAN head is not armed until the gate is
    # green on that SHA: arming it early can merge with no gate.
    if (
        is_agent_pr(pr)
        and not pr.auto_merge
        and not _gate_on_head(pr)
        and not _head_moved(pr)
        and _blocked_for_arming(pr)
    ):
        return Decision(
            number=pr.number,
            outcome="enable_auto_merge",
            reason="agent_pr_auto_merge",
            head_sha=pr.head_sha,
            title=pr.title,
            url=pr.url,
            head_ref=pr.head_ref,
            gate_url=pr.gate_url,
            gate_sha=pr.gate_sha or "",
            detail=pr.gate_conclusion or "absent",
        )
    if (
        is_agent_pr(pr)
        and pr.auto_merge
        and not _gate_on_head(pr)
        and not _head_moved(pr)
        and _blocked_for_arming(pr)
    ):
        return _skip(pr, "auto_merge_pending", pr.gate_conclusion or "absent")
    reason, detail = _wait_reason(pr)
    if reason == "gate_not_success" and is_agent_pr(pr) and _clean(pr):
        detail = "auto_merge_after_gate_on_head"
    return _skip(pr, reason, detail)


class Actuator:
    """Side effects the sweep can perform. Tests pass a fake."""

    def head_sha(self, number: int) -> str:
        raise NotImplementedError

    def squash_merge(self, number: int, sha: str, title: str) -> tuple[bool, str, str]:
        raise NotImplementedError

    def enable_auto_merge(self, number: int) -> tuple[bool, str]:
        raise NotImplementedError

    def disable_auto_merge(self, number: int) -> None:
        raise NotImplementedError


def apply_decision(decision: Decision, actuator: Actuator, *, dry_run: bool) -> Decision:
    """Re-read the head, then merge or arm. Dry-run returns the decision unchanged."""
    if decision.reason == "two_gate_failures" and decision.detail == "disable_auto_merge" and not dry_run:
        actuator.disable_auto_merge(decision.number)
        return decision
    if dry_run or decision.outcome == "skip":
        return decision
    if decision.outcome == "merge":
        current = actuator.head_sha(decision.number)
        if not current or current != decision.head_sha:
            return replace(decision, outcome="skip", reason="head_moved", detail="rechecked")
        ok, landing, err = actuator.squash_merge(decision.number, decision.head_sha, decision.title)
        if not ok:
            return replace(decision, outcome="skip", reason="merge_rejected", detail=err)
        return replace(decision, landing_sha=landing or decision.head_sha)
    if decision.outcome == "enable_auto_merge":
        ok, err = actuator.enable_auto_merge(decision.number)
        if not ok:
            return replace(decision, outcome="skip", reason="auto_merge_enable_failed", detail=err)
        return decision
    return decision


def display_outcome(outcome: str, *, dry_run: bool) -> str:
    if not dry_run:
        return outcome
    return {
        "merge": "would_merge",
        "enable_auto_merge": "would_enable_auto_merge",
    }.get(outcome, outcome)


def public_error(text: str) -> str:
    cleaned = re.sub(r"(?i)(token|authorization|bearer)\s+\S+", r"\1 [redacted]", text or "")
    cleaned = re.sub(r"gh[pousr]_\w+", "[redacted]", cleaned)
    return cleaned.replace("\n", " ").strip()[:240]


def failure_ids(events: list[dict[str, Any]], number: int, comments: list[str]) -> frozenset[str]:
    """Same two-failure identity the dispatcher uses for gate-fixer escalation."""
    found: set[str] = set()
    for event in events:
        if event.get("type") != "github.gate.failed" or event.get("pr_number") != number:
            continue
        blob = f"{event.get('event_id') or ''} {(event.get('payload') or {}).get('evidence_url') or ''}"
        runs = set(RUN_IN_EVENT_RE.findall(blob))
        if runs:
            found.update(runs)
        elif event.get("event_id"):
            found.add(f"event:{event['event_id']}")
    for body in comments:
        found.update(FAIL_COMMENT_RE.findall(body))
    return frozenset(found)


def pick_gate(contexts: list[dict[str, Any]], head_sha: str) -> tuple[str | None, str | None, str]:
    """Prefer the verify-gate check that ran on the current head."""
    on_head: list[tuple[str, str, str]] = []
    other: list[tuple[str, str, str]] = []
    for node in contexts:
        if not isinstance(node, dict) or node.get("__typename") != "CheckRun":
            continue
        if node.get("name") != GATE_JOB:
            continue
        suite = node.get("checkSuite") or {}
        workflow = ((suite.get("workflowRun") or {}).get("workflow") or {}).get("name")
        if workflow and workflow != GATE_WORKFLOW:
            continue
        oid = ((suite.get("commit") or {}).get("oid")) or ""
        conclusion = (node.get("conclusion") or "PENDING").upper()
        url = str(node.get("detailsUrl") or "")
        bucket = on_head if oid and oid == head_sha else other
        bucket.append((conclusion, oid, url))
    for conclusion, oid, url in on_head:
        if conclusion == "SUCCESS":
            return conclusion, oid, url
    if on_head:
        return on_head[-1]
    if other:
        return other[-1]
    return None, None, ""


def pull_from_node(node: dict[str, Any], events: list[dict[str, Any]]) -> PullView | None:
    number = node.get("number")
    if not isinstance(number, int):
        return None
    author = node.get("author") or {}
    labels = frozenset(
        str(item.get("name") or "")
        for item in ((node.get("labels") or {}).get("nodes") or [])
        if isinstance(item, dict) and item.get("name")
    )
    comments = [
        str(item.get("body") or "")
        for item in ((node.get("comments") or {}).get("nodes") or [])
        if isinstance(item, dict)
    ]
    head_sha = str(node.get("headRefOid") or "")
    contexts: list[dict[str, Any]] = []
    commits = ((node.get("commits") or {}).get("nodes") or [])
    if commits and isinstance(commits[0], dict):
        rollup = ((commits[0].get("commit") or {}).get("statusCheckRollup") or {})
        contexts = [
            item
            for item in ((rollup.get("contexts") or {}).get("nodes") or [])
            if isinstance(item, dict)
        ]
    conclusion, gate_sha, gate_url = pick_gate(contexts, head_sha)
    return PullView(
        number=number,
        title=str(node.get("title") or ""),
        url=str(node.get("url") or ""),
        base_ref=str(node.get("baseRefName") or ""),
        head_ref=str(node.get("headRefName") or ""),
        head_sha=head_sha,
        draft=bool(node.get("isDraft")),
        merge_state=str(node.get("mergeStateStatus") or ""),
        mergeable=str(node.get("mergeable") or ""),
        auto_merge=bool(node.get("autoMergeRequest")),
        author_login=str(author.get("login") or ""),
        author_type=str(author.get("__typename") or ""),
        labels=labels,
        gate_conclusion=conclusion,
        gate_sha=gate_sha,
        gate_url=gate_url,
        failure_run_ids=failure_ids(events, number, comments),
        body=str(node.get("body") or ""),
    )


def _event(
    event_type: str,
    *,
    repo: str,
    pr_number: int | None,
    event_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    return oe.make_event(
        event_type,
        repo=repo,
        actor=ACTOR,
        pr_number=pr_number,
        payload=payload,
        event_id=event_id,
        source=SOURCE,
    )


def events_for(
    rows: list[tuple[PullView, Decision]],
    policy: Policy,
    *,
    repo: str,
    trigger: str,
    dry_run: bool,
    evidence_url: str,
    run_id: str,
) -> list[dict[str, Any]]:
    """Lifecycle, per-PR decisions, and the pause event. No network."""
    prefix = "dry:" if dry_run else ""
    events: list[dict[str, Any]] = [
        _event(
            "agent.cycle.started",
            repo=repo,
            pr_number=None,
            event_id=f"merge-sweep:{prefix}{run_id}:started",
            payload={
                "role": "fleet",
                "cost_class": oe.COST_CLASS_OPERATING,
                "backlog_item": "merge-sweep",
                "dispatch_trigger": trigger,
                "dry_run": dry_run,
                "reason": "merge_sweep",
                "revert_rate_rolling_7d": policy.rate,
                "budget": policy.budget,
                "evidence_url": evidence_url,
            },
        )
    ]
    halt = policy.halt_reason
    if halt:
        events.append(
            _event(
                "github.merge.paused",
                repo=repo,
                pr_number=None,
                event_id=f"merge-sweep:{prefix}paused:{halt}",
                payload={
                    "reason": halt,
                    "action": "auto_merge_paused",
                    "revert_rate_rolling_7d": policy.rate,
                    "budget": policy.budget,
                    "dry_run": dry_run,
                    "evidence_url": evidence_url,
                    "dispatch_trigger": trigger,
                    "reauthorized": policy.reauthorized,
                },
            )
        )
        # Measured breach and an unreadable rate both wake escalation.
        # Unknown is not a budget breach; the reason field says which.
        events.append(
            _event(
                "agent.cycle.escalated",
                repo=repo,
                pr_number=None,
                event_id=f"merge-sweep:{prefix}escalated:{halt}",
                payload={
                    "reason": halt if halt != "revert_rate_budget" else "revert_rate_budget",
                    "action": "auto_merge_paused",
                    "decision": "escalated",
                    "role": "escalation",
                    "cost_class": oe.COST_CLASS_OPERATING,
                    "consumer": "escalation",
                    "revert_rate_rolling_7d": policy.rate,
                    "budget": policy.budget,
                    "dry_run": dry_run,
                    "evidence_url": evidence_url,
                    "dispatch_trigger": trigger,
                },
            )
        )
    merged = enabled = skipped = 0
    for _pr, decision in rows:
        if decision.outcome == "merge":
            merged += 1
            landing = decision.landing_sha or decision.head_sha
            events.append(
                _event(
                    "github.pr.merged",
                    repo=repo,
                    pr_number=decision.number,
                    event_id=f"github.pr.merged:{prefix}{decision.number}:{decision.head_sha}",
                    payload={
                        "sha": landing,
                        "subject": decision.title,
                        "kind": MERGE_METHOD,
                        "is_revert_landing": is_revert_landing(decision.title, decision.head_ref),
                        "automated": True,
                        "gate_run_url": decision.gate_url,
                        "dry_run": dry_run,
                        "performed": not dry_run,
                        "head_sha": decision.head_sha,
                        "reason": decision.reason,
                        "evidence_url": evidence_url,
                        "dispatch_trigger": trigger,
                    },
                )
            )
            continue
        if decision.outcome == "enable_auto_merge":
            enabled += 1
            events.append(
                _event(
                    "github.merge.enabled",
                    repo=repo,
                    pr_number=decision.number,
                    event_id=f"github.merge.enabled:{prefix}{decision.number}:{decision.head_sha}",
                    payload={
                        "merge_method": MERGE_METHOD,
                        "reason": decision.reason,
                        "dry_run": dry_run,
                        "performed": not dry_run,
                        "head_sha": decision.head_sha,
                        "evidence_url": evidence_url,
                        "dispatch_trigger": trigger,
                    },
                )
            )
            continue
        skipped += 1
        events.append(
            _event(
                "agent.dispatcher.skipped",
                repo=repo,
                pr_number=decision.number,
                event_id=f"merge-sweep:{prefix}{decision.number}:{decision.head_sha}:{decision.reason}",
                payload={
                    "decision": "skipped",
                    "reason": decision.reason,
                    "detail": decision.detail,
                    "dispatch_trigger": trigger,
                    "role": "fleet",
                    "cost_class": oe.COST_CLASS_OPERATING,
                    "consumer": "fleet",
                    "backlog_item": "merge-sweep",
                    "dry_run": dry_run,
                    "idempotency_key": f"merge:{decision.number}:{decision.head_sha}:{decision.reason}",
                    "evidence_url": decision.url or evidence_url,
                    "head_sha": decision.head_sha,
                },
            )
        )
    events.append(
        _event(
            "agent.cycle.completed",
            repo=repo,
            pr_number=None,
            event_id=f"merge-sweep:{prefix}{run_id}:completed",
            payload={
                "role": "fleet",
                "cost_class": oe.COST_CLASS_OPERATING,
                "backlog_item": "merge-sweep",
                "dispatch_trigger": trigger,
                "dry_run": dry_run,
                "reason": halt or "completed",
                "merged_count": merged,
                "enabled_count": enabled,
                "skipped_count": skipped,
                "revert_rate_rolling_7d": policy.rate,
                "budget": policy.budget,
                "evidence_url": evidence_url,
                "reauthorized": policy.reauthorized,
            },
        )
    )
    return events


def render_summary(
    rows: list[tuple[PullView, Decision]],
    policy: Policy,
    *,
    trigger: str,
    dry_run: bool,
    gate_required: bool | None,
) -> str:
    halt = policy.halt_reason or ""
    rate = "unknown" if policy.rate is None else f"{policy.rate:.4f}"
    lines = [
        "## Merge sweep",
        "",
        f"- Trigger: `{trigger}`",
        f"- Dry-run: `{str(dry_run).lower()}`",
        f"- Rolling 7d revert rate: `{rate}`",
        f"- Budget (`REVERT_RATE_BUDGET_ROLLING_7D`): `{policy.budget:.4f}`",
        f"- Halt: `{halt or 'no'}`",
        f"- Reauthorized: `{str(policy.reauthorized).lower()}`",
        f"- verify-gate required by ruleset: `{gate_required}`",
        "",
        "| PR | Outcome | Reason | Detail | Merge state | Gate | Agent | Auto-merge |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for pr, decision in rows:
        title = pr.title.replace("|", "/")[:48]
        gate = pr.gate_conclusion or "absent"
        if pr.gate_sha and pr.gate_sha == pr.head_sha:
            match = "sha-match"
        elif pr.gate_sha:
            match = "sha-differ"
        else:
            match = "no-sha"
        lines.append(
            "| "
            + " | ".join(
                [
                    f"#{pr.number} {title}",
                    display_outcome(decision.outcome, dry_run=dry_run),
                    decision.reason,
                    (decision.detail or "").replace("|", "/")[:40],
                    pr.merge_state or pr.mergeable or "",
                    f"{gate} {match}",
                    "yes" if is_agent_pr(pr) else "no",
                    "yes" if pr.auto_merge else "no",
                ]
            )
            + " |"
        )
    if not halt:
        lines.extend(
            [
                "",
                "Agent PRs with verify-gate SUCCESS on the current head get squash auto-merge on this cycle.",
                "A CLEAN head is not armed before that success. UNSTABLE (a failing check on the head) is not armed.",
            ]
        )
    if halt == "revert_rate_budget":
        lines.extend(
            [
                "",
                "Auto-merge is paused because the rolling 7-day revert rate is over budget.",
                "Re-enable: close the `auto-merge-paused` issue after the rate is back at or under budget,",
                "or add the `auto-merge-reauthorized` label to that issue to resume while the rate is still over.",
                "An unknown rate also pauses merges and is not waived by that label.",
            ]
        )
    elif halt == "revert_rate_unknown":
        lines.extend(
            [
                "",
                "Auto-merge is paused because the rolling 7-day rate could not be measured.",
                "The sweep does not merge until `tools/reverts/compute_metrics.py` can read the rate.",
            ]
        )
    elif halt == "auto_merge_paused":
        lines.extend(
            [
                "",
                "Auto-merge is paused by an open `auto-merge-paused` issue or the pause sentinel.",
                "Re-enable: close that issue once the rolling rate is at or under budget,",
                "or add `auto-merge-reauthorized` to resume early.",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def append_events(log_path: Path, events: list[dict[str, Any]]) -> None:
    existing = {event.get("event_id") for event in oe.load_events_jsonl(log_path)}
    for event in events:
        if event.get("event_id") in existing:
            continue
        oe.append_event_jsonl(log_path, event)
        existing.add(event.get("event_id"))


def write_step_summary(text: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(text)
        if not text.endswith("\n"):
            handle.write("\n")


class GhActuator(Actuator):
    def __init__(self, repo: str):
        self.repo = repo

    def _run(self, args: list[str], *, stdin: str | None = None, timeout: int = 40) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["gh", *args],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps({"query": query, "variables": variables})
        proc = self._run(["api", "graphql", "--input", "-"], stdin=payload, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError(public_error(proc.stderr or proc.stdout))
        try:
            data = json.loads(proc.stdout or "{}")
        except json.JSONDecodeError as exc:
            raise RuntimeError("graphql response was not json") from exc
        if data.get("errors"):
            message = data["errors"][0].get("message", "graphql error") if isinstance(data["errors"], list) else "graphql error"
            raise RuntimeError(public_error(str(message)))
        return data

    def head_sha(self, number: int) -> str:
        proc = self._run(
            ["pr", "view", str(number), "--repo", self.repo, "--json", "headRefOid"],
            timeout=25,
        )
        if proc.returncode != 0:
            return ""
        try:
            return str(json.loads(proc.stdout or "{}").get("headRefOid") or "")
        except json.JSONDecodeError:
            return ""

    def squash_merge(self, number: int, sha: str, title: str) -> tuple[bool, str, str]:
        body = json.dumps(
            {
                "merge_method": MERGE_METHOD,
                "sha": sha,
                "commit_title": title[:250],
            }
        )
        proc = self._run(
            ["api", "--method", "PUT", f"repos/{self.repo}/pulls/{number}/merge", "--input", "-"],
            stdin=body,
            timeout=40,
        )
        if proc.returncode != 0:
            return False, "", public_error(proc.stderr or proc.stdout)
        try:
            data = json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            return False, "", "merge response was not json"
        if not data.get("merged"):
            return False, "", public_error(str(data.get("message") or "not merged"))
        return True, str(data.get("sha") or ""), ""

    def enable_auto_merge(self, number: int) -> tuple[bool, str]:
        proc = self._run(
            ["pr", "view", str(number), "--repo", self.repo, "--json", "id,autoMergeRequest"],
            timeout=25,
        )
        if proc.returncode != 0:
            return False, public_error(proc.stderr or proc.stdout)
        try:
            view = json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            return False, "pr view was not json"
        if view.get("autoMergeRequest"):
            return True, "already"
        node = view.get("id")
        if not node:
            return False, "missing pull request node id"
        try:
            self.graphql(ENABLE_AUTO_MERGE, {"id": node})
        except RuntimeError as exc:
            return False, public_error(str(exc))
        return True, ""

    def disable_auto_merge(self, number: int) -> None:
        self._run(
            ["pr", "merge", str(number), "--repo", self.repo, "--disable-auto"],
            timeout=25,
        )


def collect_open_pulls(actuator: GhActuator, events: list[dict[str, Any]]) -> list[PullView]:
    owner, name = actuator.repo.split("/", 1)
    cursor: str | None = None
    pulls: list[PullView] = []
    while True:
        data = actuator.graphql(OPEN_PRS_QUERY, {"owner": owner, "name": name, "cursor": cursor})
        repo = ((data.get("data") or {}).get("repository") or {})
        connection = repo.get("pullRequests") or {}
        for node in connection.get("nodes") or []:
            if isinstance(node, dict):
                view = pull_from_node(node, events)
                if view is not None:
                    pulls.append(view)
        page = connection.get("pageInfo") or {}
        if not page.get("hasNextPage"):
            break
        cursor = page.get("endCursor")
        if not cursor:
            break
    return pulls


def check_suite_is_verify_gate(repo: str, event: dict[str, Any]) -> bool:
    """True only when this check_suite contains the verify-gate job."""
    suite = event.get("check_suite") if isinstance(event.get("check_suite"), dict) else {}
    app = suite.get("app") if isinstance(suite.get("app"), dict) else {}
    slug = str(app.get("slug") or "")
    if slug and slug != "github-actions":
        return False
    suite_id = suite.get("id")
    if not suite_id:
        return False
    try:
        proc = subprocess.run(
            [
                "gh",
                "api",
                f"repos/{repo}/check-suites/{suite_id}/check-runs",
                "--jq",
                ".check_runs[].name",
            ],
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return False
    if proc.returncode != 0:
        return False
    names = {line.strip() for line in (proc.stdout or "").splitlines()}
    return GATE_JOB in names


def probe_gate_required(repo: str) -> bool | None:
    """True when a ruleset requires the verify-gate check. None if unreadable."""
    try:
        proc = subprocess.run(
            ["gh", "api", f"repos/{repo}/rulesets", "--jq", ".[].id"],
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    if proc.returncode != 0:
        return None
    ids = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
    saw_ruleset = False
    for ruleset_id in ids:
        try:
            full = subprocess.run(
                ["gh", "api", f"repos/{repo}/rulesets/{ruleset_id}"],
                capture_output=True,
                text=True,
                timeout=25,
                check=False,
            )
        except (subprocess.TimeoutExpired, OSError):
            return None
        if full.returncode != 0:
            return None
        try:
            payload = json.loads(full.stdout or "{}")
        except json.JSONDecodeError:
            return None
        saw_ruleset = True
        for rule in payload.get("rules") or []:
            if not isinstance(rule, dict) or rule.get("type") != "required_status_checks":
                continue
            checks = (rule.get("parameters") or {}).get("required_status_checks") or []
            for check in checks:
                context = str((check or {}).get("context") or "")
                if context == GATE_JOB or context.endswith("/" + GATE_JOB):
                    return True
    return False if saw_ruleset or ids == [] else None


def probe_reauthorized(repo: str) -> bool:
    try:
        proc = subprocess.run(
            [
                "gh",
                "issue",
                "list",
                "--repo",
                repo,
                "--state",
                "open",
                "--label",
                REAUTH_LABEL,
                "--limit",
                "5",
                "--json",
                "number",
            ],
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return False
    if proc.returncode != 0:
        return False
    try:
        return bool(json.loads(proc.stdout or "[]"))
    except json.JSONDecodeError:
        return False


def checkout_branch() -> str:
    """Feature branch of this checkout. Empty on main, master, or a detached HEAD."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return ""
    if proc.returncode != 0:
        return ""
    branch = (proc.stdout or "").strip()
    if branch in {"", "HEAD", "main", "master"}:
        return ""
    return branch


def self_identity(repo: str, explicit: set[int]) -> tuple[frozenset[int], str, str]:
    """PRs this run must not merge: the invocation's PR, and the checkout's PR off main.

    `gh pr view --repo` requires a branch or number. Passing the checkout branch
    is what makes a local or workflow_dispatch run skip its own PR.
    """
    numbers = set(explicit)
    ref = os.environ.get("GITHUB_REF", "")
    sha = os.environ.get("GITHUB_SHA", "")
    head_ref = os.environ.get("GITHUB_HEAD_REF", "")
    on_main_actions = os.environ.get("GITHUB_ACTIONS") == "true" and ref == "refs/heads/main"
    self_sha = ""
    if not on_main_actions and ref and ref != "refs/heads/main" and sha:
        self_sha = sha
    branch = "" if on_main_actions else checkout_branch()
    if branch and not head_ref:
        head_ref = branch
    if branch:
        try:
            proc = subprocess.run(
                [
                    "gh",
                    "pr",
                    "view",
                    branch,
                    "--repo",
                    repo,
                    "--json",
                    "number,headRefOid,headRefName",
                ],
                capture_output=True,
                text=True,
                timeout=25,
                check=False,
            )
        except (subprocess.TimeoutExpired, OSError):
            proc = None
        if proc is not None and proc.returncode == 0:
            try:
                view = json.loads(proc.stdout or "{}")
            except json.JSONDecodeError:
                view = {}
            if isinstance(view.get("number"), int):
                numbers.add(int(view["number"]))
            if not self_sha and view.get("headRefOid"):
                self_sha = str(view["headRefOid"])
            if view.get("headRefName"):
                head_ref = str(view["headRefName"])
    return frozenset(numbers), self_sha, head_ref


def enforce_budget_pause(*, root: Path, repo: str, budget: float, evidence_url: str, dry_run: bool) -> None:
    """Hand a measured breach to the G1 pause script. Dry-run does not call it."""
    if dry_run:
        return
    script = root / "tools" / "reverts" / "check_budget_and_pause.py"
    if not script.exists():
        print("NOTICE: check_budget_and_pause.py missing; merges already withheld", file=sys.stderr)
        return
    try:
        proc = subprocess.run(
            [
                sys.executable,
                str(script),
                "--ref",
                "HEAD",
                "--budget",
                str(budget),
                "--repo",
                repo,
                "--evidence-url",
                evidence_url,
                "--events-log",
                "artifacts/build-events/events.jsonl",
                "--pause-sentinel",
                "artifacts/build-events/auto-merge-pause.json",
            ],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"NOTICE: pause script failed: {exc}", file=sys.stderr)
        return
    print(f"pause-script rc={proc.returncode}")
    if proc.returncode not in {0, 2}:
        print(f"NOTICE: pause script: {public_error(proc.stderr or proc.stdout)}", file=sys.stderr)


def run(
    *,
    repo: str,
    root: Path,
    trigger: str,
    dry_run: bool,
    log_path: Path,
    budget: float,
    rate: float | None,
    pause_issue: bool,
    sentinel: bool,
    close_prs: set[int],
    events: list[dict[str, Any]],
    explicit_self_prs: set[int],
    evidence_url: str,
    run_id: str,
    no_github: bool,
) -> None:
    """Read open PRs, decide, and (unless dry-run) merge or arm. Always logs."""
    gate_required: bool | None = None
    reauthorized = False
    self_prs: frozenset[int] = frozenset(explicit_self_prs)
    self_sha = ""
    self_ref = os.environ.get("GITHUB_HEAD_REF", "")
    pulls: list[PullView] = []
    actuator: Actuator | None = None
    if no_github:
        print("MERGE-SWEEP: skipped reason=github_unavailable")
    else:
        try:
            gh = GhActuator(repo)
            reauthorized = probe_reauthorized(repo)
            gate_required = probe_gate_required(repo)
            self_prs, self_sha, self_ref = self_identity(repo, explicit_self_prs)
            pulls = collect_open_pulls(gh, events)
            actuator = gh
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            print(f"NOTICE: merge sweep could not read GitHub: {public_error(str(exc))}", file=sys.stderr)
            actuator = None
            pulls = []
            no_github = True
    policy = Policy(
        budget=budget,
        rate=rate,
        pause_issue=pause_issue,
        reauthorized=reauthorized,
        sentinel=sentinel,
        self_prs=self_prs,
        self_head_sha=self_sha,
        self_head_ref=self_ref,
        close_prs=frozenset(close_prs),
        gate_required=gate_required,
    )
    if no_github:
        rows: list[tuple[PullView, Decision]] = []
    else:
        assert actuator is not None
        rows = []
        for pr in pulls:
            decision = apply_decision(decide(pr, policy), actuator, dry_run=dry_run)
            rows.append((pr, decision))
    if policy.halt_reason == "revert_rate_budget":
        enforce_budget_pause(
            root=root,
            repo=repo,
            budget=budget,
            evidence_url=evidence_url,
            dry_run=dry_run,
        )
    log_events = events_for(
        rows,
        policy,
        repo=repo,
        trigger=trigger,
        dry_run=dry_run,
        evidence_url=evidence_url,
        run_id=run_id,
    )
    if no_github:
        log_events.insert(
            1,
            _event(
                "agent.dispatcher.skipped",
                repo=repo,
                pr_number=None,
                event_id=f"merge-sweep:{'dry:' if dry_run else ''}{run_id}:github",
                payload={
                    "decision": "skipped",
                    "reason": "github_unavailable",
                    "dispatch_trigger": trigger,
                    "role": "fleet",
                    "cost_class": oe.COST_CLASS_OPERATING,
                    "consumer": "fleet",
                    "backlog_item": "merge-sweep",
                    "dry_run": dry_run,
                    "idempotency_key": f"merge-sweep:{run_id}:github",
                    "evidence_url": evidence_url,
                },
            ),
        )
    append_events(log_path, log_events)
    summary = render_summary(rows, policy, trigger=trigger, dry_run=dry_run, gate_required=gate_required)
    write_step_summary(summary)
    print(summary)
    for pr, decision in rows:
        print(
            "MERGE-SWEEP: "
            + json.dumps(
                {
                    "pr": pr.number,
                    "outcome": display_outcome(decision.outcome, dry_run=dry_run),
                    "reason": decision.reason,
                    "detail": decision.detail,
                    "merge_state": pr.merge_state,
                    "mergeable": pr.mergeable,
                    "gate": pr.gate_conclusion,
                    "gate_sha_match": bool(pr.gate_sha and pr.gate_sha == pr.head_sha),
                    "head_ref": pr.head_ref,
                    "draft": pr.draft,
                    "agent": is_agent_pr(pr),
                    "auto_merge": pr.auto_merge,
                    "title": pr.title,
                },
                sort_keys=True,
            )
        )
