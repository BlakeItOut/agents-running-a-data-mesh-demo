#!/usr/bin/env python3
"""Emit pr.merged (and revert.merged when applicable) for each PR landing in a push.

Metrics are event-driven: every merge emits the REVERTS.md ledger fields.
Recomputable later from artifacts/build-events/events.jsonl + git history.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from events import (  # noqa: E402
    DEFAULT_LOG,
    append_event,
    make_event,
    merge_ledger_payload,
)
from identify_revert_target import classify, commits_in_range  # noqa: E402

AUTOMATED_BRANCH_RE = re.compile(r"automated-revert/", re.I)


def run(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def is_automated_revert_landing(sha: str, kind: str, subject: str) -> bool:
    if kind == "merge":
        m = re.match(r"^Merge pull request #\d+ from (.+)$", subject)
        if m and AUTOMATED_BRANCH_RE.search(m.group(1)):
            return True
    if subject.lower().startswith("revert:") and "automated revert" in subject.lower():
        return True
    return False


def extract_reverted_sha_from_commit(sha: str) -> str | None:
    body = run(["git", "log", "-1", "--pretty=format:%B", sha])
    m = re.search(r"\b([0-9a-f]{40})\b", body)
    return m.group(1) if m else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "local/repo"))
    parser.add_argument("--actor", default=os.environ.get("GITHUB_ACTOR", "system"))
    parser.add_argument("--log-file", default=str(DEFAULT_LOG))
    parser.add_argument("--gate-run-url", default="")
    args = parser.parse_args()

    log_path = Path(args.log_file)
    emitted: list[dict] = []

    for sha in commits_in_range(args.before, args.after):
        hit = classify(sha)
        if not hit:
            continue
        subject = hit["subject"]
        kind = hit["kind"]
        pr = hit.get("pr")
        automated_landing = is_automated_revert_landing(sha, kind, subject)
        is_revert = automated_landing or subject.startswith("Revert ") or subject.lower().startswith(
            "revert:"
        )
        occurred = run(["git", "log", "-1", "--pretty=format:%cI", sha])
        if occurred.endswith("+00:00"):
            occurred = occurred[:-6] + "Z"
        payload = merge_ledger_payload(
            sha=sha,
            subject=subject,
            kind=kind,
            is_revert_landing=is_revert,
            automated=automated_landing,
            gate_run_url=args.gate_run_url or None,
            reverted_sha=extract_reverted_sha_from_commit(sha) if is_revert else None,
        )
        event = make_event(
            "pr.merged",
            repo=args.repo,
            actor=args.actor,
            pr_number=pr,
            payload=payload,
            occurred_at=occurred if "T" in occurred else None,
        )
        append_event(log_path, event)
        emitted.append(event)

        if is_revert:
            rev_payload = dict(payload)
            rev_payload["source_event"] = "pr.merged"
            rev_event = make_event(
                "revert.merged",
                repo=args.repo,
                actor=args.actor,
                pr_number=pr,
                payload=rev_payload,
                occurred_at=event["occurred_at"],
            )
            append_event(log_path, rev_event)
            emitted.append(rev_event)

    print(json.dumps({"emitted": len(emitted), "log_file": str(log_path), "events": emitted}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
