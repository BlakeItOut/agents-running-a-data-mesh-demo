#!/usr/bin/env python3
"""Poll Confluent Flink Statements API until a statement reaches a desired phase.

Credentials come from environment (loaded via load_flink_env_from_tfstate.py).
Never prints API key/secret values — only statement name, phase, and detail.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request


TERMINAL_BAD = frozenset({"FAILED", "FAILING", "DELETING"})


def _auth_header(api_key: str, api_secret: str) -> str:
    token = base64.b64encode(f"{api_key}:{api_secret}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def _get(url: str, auth: str) -> tuple[int, dict | str]:
    req = urllib.request.Request(
        url,
        headers={"Authorization": auth, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return exc.code, raw


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="Flink statement name")
    parser.add_argument(
        "--want",
        default="RUNNING",
        help="Comma-separated acceptable phases (default: RUNNING)",
    )
    parser.add_argument("--timeout-seconds", type=int, default=600)
    parser.add_argument("--poll-seconds", type=float, default=10.0)
    parser.add_argument("--rest-endpoint", default=os.environ.get("FLINK_REST_ENDPOINT", ""))
    parser.add_argument("--org-id", default=os.environ.get("FLINK_ORG_ID", ""))
    parser.add_argument("--env-id", default=os.environ.get("FLINK_ENV_ID", ""))
    parser.add_argument("--api-key", default=os.environ.get("FLINK_API_KEY", ""))
    parser.add_argument("--api-secret", default=os.environ.get("FLINK_API_SECRET", ""))
    args = parser.parse_args(argv)

    want = {p.strip().upper() for p in args.want.split(",") if p.strip()}
    if not want:
        raise SystemExit("--want must list at least one phase")

    missing = [
        n
        for n, v in (
            ("FLINK_REST_ENDPOINT", args.rest_endpoint),
            ("FLINK_ORG_ID", args.org_id),
            ("FLINK_ENV_ID", args.env_id),
            ("FLINK_API_KEY", args.api_key),
            ("FLINK_API_SECRET", args.api_secret),
        )
        if not v
    ]
    if missing:
        raise SystemExit(f"missing required config: {', '.join(missing)}")

    auth = _auth_header(args.api_key, args.api_secret)
    url = (
        f"{args.rest_endpoint.rstrip('/')}/sql/v1/organizations/{args.org_id}"
        f"/environments/{args.env_id}/statements/{args.name}"
    )

    deadline = time.monotonic() + args.timeout_seconds
    last = "UNKNOWN"
    detail = ""
    while time.monotonic() < deadline:
        code, body = _get(url, auth)
        if code == 404:
            last, detail = "NOT_FOUND", "statement not found"
        elif code != 200:
            last, detail = f"HTTP_{code}", str(body)[:300]
        else:
            status = body.get("status") if isinstance(body, dict) else {}
            last = (status or {}).get("phase") if isinstance(status, dict) else "UNKNOWN"
            last = last or "UNKNOWN"
            detail = ""
            if isinstance(status, dict) and isinstance(status.get("detail"), str):
                detail = status["detail"].strip()
            if last in TERMINAL_BAD:
                print(f"FAIL name={args.name} phase={last} detail={detail}", flush=True)
                return 1
            if last in want:
                print(f"OK name={args.name} phase={last}", flush=True)
                return 0
        print(f"wait name={args.name} phase={last}", flush=True)
        time.sleep(args.poll_seconds)

    print(
        f"TIMEOUT name={args.name} last_phase={last} detail={detail}",
        file=sys.stderr,
        flush=True,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
