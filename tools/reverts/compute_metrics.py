#!/usr/bin/env python3
"""Compute revert metrics from git history on the current branch tip (usually main).

Definitions match REVERTS.md. Prints human-readable summary and optional JSON.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional


PR_MERGE_RE = re.compile(r"^Merge pull request #(\d+) from (.+)$")
SQUASH_RE = re.compile(r"\(#(\d+)\)$")
REVERT_SUBJ_RE = re.compile(r'^Revert "(.*)"$')


def run(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def git_lines(cmd: list[str]) -> list[str]:
    out = run(cmd)
    return out.splitlines() if out else []


@dataclass
class Landing:
    hash: str
    ts: datetime
    subject: str
    kind: str  # merge | squash
    pr: Optional[int]
    from_branch: Optional[str]
    is_revert_pr: bool


@dataclass
class Revert:
    hash: str
    ts: datetime
    subject: str
    reverted_subject: Optional[str]
    introduced_by: Optional[str]
    introduced_pr: Optional[int]
    automated: bool
    time_to_revert_sec: Optional[float]


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


def load_landings(ref: str) -> list[Landing]:
    landings: list[Landing] = []
    for line in git_lines(
        ["git", "log", ref, "--merges", "--pretty=format:%H%x00%cI%x00%s"]
    ):
        h, ts, subj = line.split("\0", 2)
        m = PR_MERGE_RE.match(subj)
        if not m:
            continue
        branch = m.group(2)
        landings.append(
            Landing(
                hash=h,
                ts=parse_ts(ts),
                subject=subj,
                kind="merge",
                pr=int(m.group(1)),
                from_branch=branch,
                is_revert_pr=("revert-" in branch.lower()),
            )
        )
    for line in git_lines(
        ["git", "log", ref, "--no-merges", "--pretty=format:%H%x00%cI%x00%s"]
    ):
        h, ts, subj = line.split("\0", 2)
        if subj.startswith("Revert "):
            continue
        m = SQUASH_RE.search(subj)
        if not m:
            continue
        landings.append(
            Landing(
                hash=h,
                ts=parse_ts(ts),
                subject=subj,
                kind="squash",
                pr=int(m.group(1)),
                from_branch=None,
                is_revert_pr=False,
            )
        )
    landings.sort(key=lambda x: x.ts)
    return landings


def is_ancestor(maybe_ancestor: str, commit: str) -> bool:
    return (
        subprocess.call(
            ["git", "merge-base", "--is-ancestor", maybe_ancestor, commit],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        == 0
    )


def first_parents(commit: str) -> list[str]:
    parts = run(["git", "rev-list", "--parents", "-n", "1", commit]).split()
    return parts[1:] if len(parts) > 1 else []


def find_introducing_landing(
    orig_hash: str, landings: list[Landing]
) -> Optional[Landing]:
    for landing in landings:
        if landing.is_revert_pr:
            continue
        if not is_ancestor(orig_hash, landing.hash):
            continue
        if landing.kind == "merge":
            parents = first_parents(landing.hash)
            if len(parents) >= 1 and not is_ancestor(orig_hash, parents[0]):
                return landing
        elif landing.kind == "squash" and landing.hash == orig_hash:
            return landing
    return None


def load_reverts(ref: str, landings: list[Landing]) -> list[Revert]:
    reverts: list[Revert] = []
    for line in git_lines(
        [
            "git",
            "log",
            ref,
            "--no-merges",
            "--pretty=format:%H%x00%cI%x00%s",
            "--grep=^Revert ",
        ]
    ):
        h, ts, subj = line.split("\0", 2)
        m = REVERT_SUBJ_RE.match(subj)
        reverted_subj = m.group(1) if m else None
        orig_hash = None
        orig_ts = None
        if reverted_subj:
            for ol in git_lines(
                [
                    "git",
                    "log",
                    ref,
                    "--pretty=format:%H%x00%cI%x00%s",
                    "--fixed-strings",
                    f"--grep={reverted_subj}",
                ]
            ):
                oh, ots, osubj = ol.split("\0", 2)
                if osubj == reverted_subj and oh != h:
                    orig_hash = oh
                    orig_ts = parse_ts(ots)
                    break
        introduced = None
        if orig_hash:
            introduced = find_introducing_landing(orig_hash, landings)
        # Automated if this revert commit was landed by a PR merge from
        # automated-revert/* (workflow branch prefix), or the revert commit
        # itself lives only on such a branch tip before merge.
        automated = False
        for landing in landings:
            if landing.kind != "merge" or not landing.from_branch:
                continue
            if "automated-revert/" not in landing.from_branch.lower():
                continue
            if is_ancestor(h, landing.hash):
                parents = first_parents(landing.hash)
                if parents and not is_ancestor(h, parents[0]):
                    automated = True
                    break
        ttr = None
        if introduced is not None:
            ttr = (parse_ts(ts) - introduced.ts).total_seconds()
        elif orig_ts is not None:
            ttr = (parse_ts(ts) - orig_ts).total_seconds()
        reverts.append(
            Revert(
                hash=h,
                ts=parse_ts(ts),
                subject=subj,
                reverted_subject=reverted_subj,
                introduced_by=introduced.hash if introduced else None,
                introduced_pr=introduced.pr if introduced else None,
                automated=automated,
                time_to_revert_sec=ttr,
            )
        )
    reverts.sort(key=lambda x: x.ts)
    return reverts


def rate(num: int, den: int) -> Optional[float]:
    if den == 0:
        return None
    return num / den


def summarize(ref: str, now: Optional[datetime] = None) -> dict:
    now = now or datetime.now(timezone.utc)
    window_start = now - timedelta(days=7)
    landings = load_landings(ref)
    merge_landings = [x for x in landings if x.kind == "merge"]
    feature_merges = [x for x in merge_landings if not x.is_revert_pr]
    reverts = load_reverts(ref, landings)
    reverted_hashes = {r.introduced_by for r in reverts if r.introduced_by}
    reverted_merges = [m for m in feature_merges if m.hash in reverted_hashes]

    merges_7d = [m for m in merge_landings if m.ts >= window_start]
    feature_7d = [m for m in feature_merges if m.ts >= window_start]
    reverted_among_7d = [m for m in feature_7d if m.hash in reverted_hashes]
    reverts_7d = [r for r in reverts if r.ts >= window_start]
    automated = [r for r in reverts if r.automated]
    ttrs = [r.time_to_revert_sec for r in reverts if r.time_to_revert_sec is not None]

    project_start = None
    start_lines = git_lines(
        ["git", "log", ref, "--reverse", "--pretty=format:%cI%x00%s"]
    )
    if start_lines:
        project_start = start_lines[0].split("\0", 1)[0]

    return {
        "as_of_utc": now.isoformat(),
        "ref": ref,
        "project_start": project_start,
        "window_start_utc": window_start.isoformat(),
        "counts": {
            "merge_commits_pr": len(merge_landings),
            "feature_merge_commits": len(feature_merges),
            "revert_pr_merge_commits": len(merge_landings) - len(feature_merges),
            "squash_landings": sum(1 for x in landings if x.kind == "squash"),
            "revert_commits": len(reverts),
            "reverted_feature_merges": len(reverted_merges),
            "automated_reverts": len(automated),
            "merge_commits_7d": len(merges_7d),
            "feature_merge_commits_7d": len(feature_7d),
            "reverted_feature_merges_among_7d_landings": len(reverted_among_7d),
            "revert_commits_7d": len(reverts_7d),
        },
        "rates": {
            "revert_rate_since_start": rate(
                len(reverted_merges), len(merge_landings)
            ),
            "revert_rate_since_start_feature_denom": rate(
                len(reverted_merges), len(feature_merges)
            ),
            "revert_rate_rolling_7d": rate(
                len(reverted_among_7d), len(merges_7d)
            ),
            "automated_revert_share": rate(len(automated), len(reverts)),
        },
        "time_to_revert_sec": {
            "samples": ttrs,
            "avg": (sum(ttrs) / len(ttrs)) if ttrs else None,
            "min": min(ttrs) if ttrs else None,
            "max": max(ttrs) if ttrs else None,
            "median": sorted(ttrs)[len(ttrs) // 2] if ttrs else None,
        },
        "reverted_merges": [
            {"hash": m.hash, "ts": m.ts.isoformat(), "subject": m.subject, "pr": m.pr}
            for m in reverted_merges
        ],
        "reverts": [asdict(r) | {"ts": r.ts.isoformat()} for r in reverts],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    summary = summarize(args.ref)
    if args.json:
        print(json.dumps(summary, indent=2, default=str))
        return 0

    c = summary["counts"]
    r = summary["rates"]
    t = summary["time_to_revert_sec"]
    print(f"as_of_utc={summary['as_of_utc']}")
    print(f"project_start={summary['project_start']}")
    print(f"merge_commits_pr={c['merge_commits_pr']}")
    print(f"reverted_feature_merges={c['reverted_feature_merges']}")
    print(f"revert_commits={c['revert_commits']}")
    print(f"revert_rate_since_start={r['revert_rate_since_start']}")
    print(f"merge_commits_7d={c['merge_commits_7d']}")
    print(
        "reverted_among_7d="
        f"{c['reverted_feature_merges_among_7d_landings']}"
    )
    print(f"revert_rate_rolling_7d={r['revert_rate_rolling_7d']}")
    print(f"automated_revert_share={r['automated_revert_share']}")
    if t["avg"] is not None:
        print(f"time_to_revert_avg_hours={t['avg'] / 3600:.2f}")
        print(f"time_to_revert_median_hours={t['median'] / 3600:.2f}")
        print(f"time_to_revert_min_hours={t['min'] / 3600:.2f}")
        print(f"time_to_revert_max_hours={t['max'] / 3600:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
