#!/usr/bin/env python3
"""Emit one named build/revert event (CLI for workflows and open_revert_pr.sh)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from events import DEFAULT_LOG, append_event, make_event  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--type", required=True)
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "local/repo"))
    parser.add_argument("--actor", default=os.environ.get("GITHUB_ACTOR", "system"))
    parser.add_argument("--pr-number", type=int, default=None)
    parser.add_argument("--log-file", default=str(DEFAULT_LOG))
    parser.add_argument(
        "--payload-json",
        default="{}",
        help="JSON object for payload (no secrets)",
    )
    args = parser.parse_args()
    payload = json.loads(args.payload_json)
    event = make_event(
        args.type,
        repo=args.repo,
        actor=args.actor,
        pr_number=args.pr_number,
        payload=payload,
    )
    append_event(Path(args.log_file), event)
    print(json.dumps(event, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
