#!/usr/bin/env python3
"""Identify the safest automated-revert target after a red verify-on-main run.

Limitation (documented in REVERTS.md): when a push range contains more than one
PR landing, git + a single gate run cannot prove which landing made main red.
This script then selects the tip-most PR landing only (safest single step back).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from typing import Optional


PR_MERGE_RE = re.compile(r"^Merge pull request #(\d+) from (.+)$")
SQUASH_RE = re.compile(r"\(#(\d+)\)$")


@dataclass
class Target:
    sha: str
    subject: str
    kind: str  # merge | squash
    pr: Optional[int]
    confidence: str  # high | low | none
    pr_landings_in_range: int
    action: str  # revert | skip
    limitation: str


def run(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def commit_subject(sha: str) -> str:
    return run(["git", "log", "-1", "--pretty=format:%s", sha])


def is_merge(sha: str) -> bool:
    parents = run(["git", "rev-list", "--parents", "-n", "1", sha]).split()
    return len(parents) >= 3


def classify(sha: str) -> Optional[dict]:
    subj = commit_subject(sha)
    if subj.startswith("Revert "):
        return None
    if is_merge(sha):
        m = PR_MERGE_RE.match(subj)
        if not m:
            return None
        return {
            "sha": sha,
            "subject": subj,
            "kind": "merge",
            "pr": int(m.group(1)),
        }
    m = SQUASH_RE.search(subj)
    if m:
        return {
            "sha": sha,
            "subject": subj,
            "kind": "squash",
            "pr": int(m.group(1)),
        }
    return None


def commits_in_range(before: str, after: str) -> list[str]:
    """Commits reachable from after but not before, oldest first."""
    if before.startswith("0" * 20):
        out = run(["git", "rev-list", "--reverse", after])
    else:
        out = run(["git", "rev-list", "--reverse", f"{before}..{after}"])
    return out.splitlines() if out else []


def identify(before: str, after: str) -> Target:
    shas = commits_in_range(before, after)
    landings = []
    for sha in shas:
        hit = classify(sha)
        if hit:
            landings.append(hit)

    if not landings:
        return Target(
            sha=after,
            subject=commit_subject(after),
            kind="unknown",
            pr=None,
            confidence="none",
            pr_landings_in_range=0,
            action="skip",
            limitation=(
                "Push range contains no recognizable PR landing (merge commit "
                "`Merge pull request #N` or squash `Subject (#N)`). Automated "
                "revert skipped — escalate instead of guessing."
            ),
        )

    tip = landings[-1]
    if len(landings) == 1:
        return Target(
            sha=tip["sha"],
            subject=tip["subject"],
            kind=tip["kind"],
            pr=tip["pr"],
            confidence="high",
            pr_landings_in_range=1,
            action="revert",
            limitation="",
        )

    return Target(
        sha=tip["sha"],
        subject=tip["subject"],
        kind=tip["kind"],
        pr=tip["pr"],
        confidence="low",
        pr_landings_in_range=len(landings),
        action="revert",
        limitation=(
            f"Push range contains {len(landings)} PR landings; a single red "
            "verify-gate run cannot attribute blame. Safest variant: revert "
            "only the tip-most PR landing and leave earlier landings in place."
        ),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    args = parser.parse_args()
    target = identify(args.before, args.after)
    print(json.dumps(asdict(target), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
