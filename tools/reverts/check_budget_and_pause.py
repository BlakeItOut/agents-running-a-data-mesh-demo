#!/usr/bin/env python3
"""Recompute rolling revert rate from git (+ optional event stream) and, on breach,
emit cycle.escalated and pause auto-merge in the same cycle.

No dashboard wait: escalation event + disable auto-merge on open PRs + open issue.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from compute_metrics import summarize  # noqa: E402
from events import DEFAULT_LOG, append_event, load_events, make_event  # noqa: E402

DEFAULT_BUDGET = 0.01
PAUSE_LABEL = "auto-merge-paused"
ESCALATION_LABEL = "cycle-escalated"


def run(cmd: list[str], check: bool = True) -> str:
    result = subprocess.run(cmd, text=True, capture_output=True, check=False)
    if check and result.returncode != 0:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(cmd)}\n{result.stderr}"
        )
    return (result.stdout or "").strip()


def ensure_labels() -> None:
    for name, color, desc in (
        (PAUSE_LABEL, "D93F0B", "Auto-merge paused (revert-rate budget)"),
        (ESCALATION_LABEL, "D93F0B", "Escalated to Blake / human exception queue"),
    ):
        subprocess.run(
            [
                "gh",
                "label",
                "create",
                name,
                "--color",
                color,
                "--description",
                desc,
            ],
            check=False,
            capture_output=True,
            text=True,
        )


def disable_auto_merge_on_open_prs() -> list[int]:
    """Pause auto-merge immediately on every open PR (same cycle, no human notice)."""
    raw = run(["gh", "pr", "list", "--state", "open", "--json", "number,autoMergeRequest"])
    if not raw:
        return []
    paused: list[int] = []
    for item in json.loads(raw):
        num = int(item["number"])
        # disable-auto is a no-op if auto-merge was not enabled
        subprocess.run(
            ["gh", "pr", "merge", str(num), "--disable-auto"],
            check=False,
            capture_output=True,
            text=True,
        )
        paused.append(num)
    return paused


def open_escalation_issue(
    *,
    rate: float,
    budget: float,
    merges_7d: int,
    reverted_7d: int,
    evidence_url: str,
) -> str | None:
    title = (
        f"[ESCALATION] revert-rate budget breached "
        f"({rate:.1%} > {budget:.0%} rolling 7d)"
    )
    # Idempotent: one open issue with this prefix
    existing = run(
        [
            "gh",
            "issue",
            "list",
            "--state",
            "open",
            "--label",
            PAUSE_LABEL,
            "--json",
            "number,title,url",
        ],
        check=False,
    )
    if existing:
        for issue in json.loads(existing or "[]"):
            if issue.get("title", "").startswith("[ESCALATION] revert-rate budget breached"):
                return issue.get("url")

    body = f"""## Escalation (`cycle.escalated` / revert-rate budget)

Rolling 7-day revert rate **{rate:.2%}** exceeded budget **{budget:.0%}**.

Per [STEERING.md](../blob/main/STEERING.md): **auto-merge is paused in this same cycle**.
Do not wait for a dashboard — this issue is the wake signal for @BlakeItOut.

### Evidence

| Field | Value |
| --- | --- |
| Rolling 7d revert rate | {rate:.4f} |
| Budget | {budget:.2f} |
| Merges in window | {merges_7d} |
| Reverted among those | {reverted_7d} |
| Gate / workflow run | {evidence_url or "n/a"} |

### Required human action

1. Review open `automated-revert` PRs and failing gate runs.
2. Keep auto-merge paused until rolling 7d rate ≤ budget (or explicitly re-authorize).
3. Close this issue and remove `{PAUSE_LABEL}` when cleared.

Labels: `{PAUSE_LABEL}`, `{ESCALATION_LABEL}`
"""
    ensure_labels()
    out = run(
        [
            "gh",
            "issue",
            "create",
            "--title",
            title,
            "--body",
            body,
            "--label",
            PAUSE_LABEL,
            "--label",
            ESCALATION_LABEL,
            "--assignee",
            "BlakeItOut",
        ],
        check=False,
    )
    return out or None


def write_pause_sentinel(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--budget", type=float, default=DEFAULT_BUDGET)
    parser.add_argument("--events-log", default=str(DEFAULT_LOG))
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "local/repo"))
    parser.add_argument("--actor", default=os.environ.get("GITHUB_ACTOR", "system"))
    parser.add_argument("--evidence-url", default="")
    parser.add_argument(
        "--pause-sentinel",
        default="artifacts/build-events/auto-merge-pause.json",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute and emit locally; do not call gh pause/issue APIs",
    )
    args = parser.parse_args()

    summary = summarize(args.ref)
    rate = summary["rates"]["revert_rate_rolling_7d"]
    merges_7d = summary["counts"]["merge_commits_7d"]
    reverted_7d = summary["counts"]["reverted_feature_merges_among_7d_landings"]
    # Event stream cross-check (recomputable anytime)
    events = load_events(Path(args.events_log))
    event_merges_7d = 0
    event_reverts_7d = 0
    window_start = datetime.fromisoformat(summary["window_start_utc"])
    for ev in events:
        try:
            ts = datetime.fromisoformat(ev["occurred_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        if ts < window_start:
            continue
        if ev.get("type") == "pr.merged" and not (ev.get("payload") or {}).get(
            "is_revert_landing"
        ):
            event_merges_7d += 1
        if ev.get("type") == "revert.merged":
            event_reverts_7d += 1

    breached = rate is not None and rate > args.budget
    result = {
        "as_of_utc": summary["as_of_utc"],
        "budget": args.budget,
        "revert_rate_rolling_7d": rate,
        "breached": breached,
        "git_merges_7d": merges_7d,
        "git_reverted_among_7d": reverted_7d,
        "event_merges_7d": event_merges_7d,
        "event_reverts_7d": event_reverts_7d,
        "events_log": args.events_log,
    }

    if not breached:
        # Clear sentinel when under budget (recovery path).
        sentinel = Path(args.pause_sentinel)
        if sentinel.exists() and not args.dry_run:
            try:
                sentinel.unlink()
            except OSError:
                pass
        print(json.dumps(result, indent=2))
        return 0

    escalation = make_event(
        "cycle.escalated",
        repo=args.repo,
        actor=args.actor,
        pr_number=None,
        payload={
            "reason": "revert_rate_budget",
            "revert_rate_rolling_7d": rate,
            "budget": args.budget,
            "merges_7d": merges_7d,
            "reverted_among_7d": reverted_7d,
            "evidence_url": args.evidence_url or None,
            "action": "auto_merge_paused",
        },
    )
    append_event(Path(args.events_log), escalation)
    result["escalation_event_id"] = escalation["event_id"]

    pause_payload = {
        "paused": True,
        "reason": "revert_rate_budget",
        "paused_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
        "revert_rate_rolling_7d": rate,
        "budget": args.budget,
        "escalation_event_id": escalation["event_id"],
        "evidence_url": args.evidence_url,
    }
    write_pause_sentinel(Path(args.pause_sentinel), pause_payload)

    if args.dry_run:
        result["dry_run"] = True
        print(json.dumps(result, indent=2))
        return 0

    paused_prs = disable_auto_merge_on_open_prs()
    issue_url = open_escalation_issue(
        rate=rate or 0.0,
        budget=args.budget,
        merges_7d=merges_7d,
        reverted_7d=reverted_7d,
        evidence_url=args.evidence_url,
    )
    result["paused_prs"] = paused_prs
    result["escalation_issue"] = issue_url
    print(json.dumps(result, indent=2))
    # Non-zero so CI surfaces the breach, but callers may treat as soft.
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
