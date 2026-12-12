#!/usr/bin/env python3
"""Helpers for build-cycle event bookkeeping (CYCLELOG, gate failures, backlog next).

Used by GitHub Actions workflows. Pure functions are unit-testable without network.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EVENT_TYPES = frozenset(
    {
        "pr.opened",
        "pr.merged",
        "pr.closed",
        "gate.passed",
        "gate.failed",
        "cycle.started",
        "cycle.completed",
        "cycle.escalated",
        "budget.spent",
    }
)

GATE_RESULT_RE = re.compile(
    r"^\s*[-|*]*\s*\**(?P<name>[A-Za-z0-9 ._/&+-]+?)\**\s*[|:]\s*\**(?P<result>PASS|FAIL|SKIP)\**",
    re.IGNORECASE | re.MULTILINE,
)

NEXT_BACKLOG_PATTERNS = (
    re.compile(
        r"(?im)^\s*(?:next\s+(?:backlog(?:\s+item)?|cycle)|backlog\s+next)\s*[:\-–—]\s*(.+)$"
    ),
    re.compile(r"(?im)^\s*next\s*[:\-–—]\s*(BACKLOG\b.+)$"),
    re.compile(r"(?is)<!--\s*cycle-next:\s*(.+?)\s*-->"),
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def make_event(
    event_type: str,
    *,
    repo: str,
    actor: str,
    pr_number: int | None = None,
    payload: dict[str, Any] | None = None,
    event_id: str | None = None,
    occurred_at: str | None = None,
) -> dict[str, Any]:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"unknown event type: {event_type}")
    event = {
        "event_id": event_id or str(uuid.uuid4()),
        "type": event_type,
        "occurred_at": occurred_at or utc_now_iso(),
        "repo": repo,
        "pr_number": pr_number,
        "actor": actor,
        "payload": payload or {},
    }
    return event


def parse_gate_results(pr_body: str | None) -> dict[str, str]:
    """Extract PASS/FAIL/SKIP rows from a PR description (VERIFY.md style)."""
    if not pr_body:
        return {}
    results: dict[str, str] = {}
    for match in GATE_RESULT_RE.finditer(pr_body):
        name = re.sub(r"\s+", " ", match.group("name")).strip(" -*|")
        result = match.group("result").upper()
        if name.lower() in {"check", "job", "name", "---"}:
            continue
        if len(name) > 80:
            continue
        results[name] = result
    return results


def extract_next_backlog_item(pr_body: str | None) -> str | None:
    """Return a next BACKLOG item named in the PR body, if any."""
    if not pr_body:
        return None
    for pattern in NEXT_BACKLOG_PATTERNS:
        match = pattern.search(pr_body)
        if match:
            item = match.group(1).strip().strip("*").strip()
            item = re.sub(r"\s+", " ", item)
            if item:
                return item
    # Fallback: explicit BACKLOG #N only when preceded by "next"
    soft = re.search(
        r"(?is)next.{0,40}?(BACKLOG\s*#?\s*\d+[^\n|]*)",
        pr_body,
    )
    if soft:
        return re.sub(r"\s+", " ", soft.group(1)).strip()
    return None


def cyclelog_has_pr(cyclelog_text: str, pr_number: int) -> bool:
    """True if CYCLELOG already has a row mentioning this PR (idempotency)."""
    # Match | #42 | or | 42 | or PR #42 or (#42) in a table row / line.
    patterns = (
        rf"\|\s*#?{pr_number}\s*\|",
        rf"\|\s*PR\s*#?{pr_number}\s*\|",
        rf"\(#?{pr_number}\)",
        rf"PR\s+#?{pr_number}\b",
    )
    return any(re.search(p, cyclelog_text) for p in patterns)


def format_gate_results(results: dict[str, str]) -> str:
    if not results:
        return "see PR body"
    return "; ".join(f"{k}={v}" for k, v in results.items())


def build_cyclelog_row(
    *,
    pr_number: int,
    title: str,
    gate_results: dict[str, str],
    date: str | None = None,
) -> str:
    unit = title.strip().replace("|", "/")
    if len(unit) > 80:
        unit = unit[:77] + "..."
    gate = format_gate_results(gate_results)
    return f"| {date or today_utc()} | {unit} | #{pr_number} | {gate} |"


def append_cyclelog_entry(cyclelog_path: Path, row: str, pr_number: int) -> bool:
    """Append a CYCLELOG row if this PR is not already present. Returns True if written."""
    text = cyclelog_path.read_text(encoding="utf-8") if cyclelog_path.exists() else ""
    if cyclelog_has_pr(text, pr_number):
        return False
    if not text.endswith("\n"):
        text += "\n"
    # Ensure header exists for empty/new files.
    if "| date |" not in text.lower():
        text = (
            "# CYCLELOG\n\n"
            "One line per completed cycle after merge: `date | unit | PR | gate result`\n\n"
            "| date | unit | PR | gate result |\n"
            "| --- | --- | --- | --- |\n"
        )
    text += row.rstrip("\n") + "\n"
    cyclelog_path.write_text(text, encoding="utf-8")
    return True


def event_json_line(event: dict[str, Any]) -> str:
    return json.dumps(event, separators=(",", ":"), ensure_ascii=False)


def escalation_issue_title(pr_number: int) -> str:
    return f"cycle.escalated: PR #{pr_number} failed verify-gate twice"


def escalation_issue_body(
    *,
    pr_number: int,
    pr_url: str,
    title: str,
    failing_checks: list[str],
    run_url: str | None = None,
) -> str:
    checks = "\n".join(f"- `{c}`" for c in failing_checks) or "- (see workflow run)"
    run_line = f"\n- Workflow run: {run_url}" if run_url else ""
    return (
        f"## Escalation (`cycle.escalated`)\n\n"
        f"The same PR failed the verification gate **twice**. "
        f"Per [CYCLES.md](../blob/main/CYCLES.md), stop cycling and escalate.\n\n"
        f"### Evidence\n\n"
        f"- PR: [{title}]({pr_url}) (#{pr_number})\n"
        f"- Failing checks:\n{checks}"
        f"{run_line}\n\n"
        f"Assignee: exception queue (@BlakeItOut).\n"
    )
