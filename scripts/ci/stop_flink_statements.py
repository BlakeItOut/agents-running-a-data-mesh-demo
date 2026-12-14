#!/usr/bin/env python3
"""Delete every Flink SQL statement in the Detroit environment.

Used only by the gated destroy path in terraform-teardown.yml, after the
destroy plan is logged and before `terraform apply` of that plan. Statements
are not in Terraform state (enable_flink_tf_statements defaults to false), so
the plan does not delete them. The pool delete can fail while they still exist.

Prints statement names and phases only. Does not print credentials or SQL.
Refuses to delete unless --execute is passed.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from deploy_flink_statements_api import (  # noqa: E402
    _auth_header,
    _request,
    _statements_url,
    delete_statement,
)

REQUIRED_ENV = (
    "FLINK_API_KEY",
    "FLINK_API_SECRET",
    "FLINK_REST_ENDPOINT",
    "FLINK_ORG_ID",
    "FLINK_ENV_ID",
)


def statement_rows(payload: object) -> list[tuple[str, str]]:
    if not isinstance(payload, dict):
        raise ValueError("statement list is not an object")
    data = payload.get("data")
    if not isinstance(data, list):
        raise ValueError("statement list has no data array")
    rows: list[tuple[str, str]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        status = item.get("status")
        phase = "UNKNOWN"
        if isinstance(status, dict) and isinstance(status.get("phase"), str):
            phase = status["phase"]
        rows.append((name.strip(), phase))
    return rows


def next_page(payload: object, rest: str) -> str | None:
    if not isinstance(payload, dict):
        return None
    metadata = payload.get("metadata")
    if not isinstance(metadata, dict):
        return None
    nxt = metadata.get("next")
    if not isinstance(nxt, str) or not nxt.strip():
        return None
    nxt = nxt.strip()
    rest_host = urlparse(rest).netloc
    next_host = urlparse(nxt).netloc
    if not next_host or next_host != rest_host:
        raise ValueError("refusing statement list link on a different host")
    return nxt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Delete statements. Without this flag the command refuses.",
    )
    args = parser.parse_args(argv)
    if not args.execute:
        print("refusing to delete Flink statements without --execute")
        return 2

    missing = [name for name in REQUIRED_ENV if not (os.environ.get(name) or "").strip()]
    if missing:
        print("missing Flink environment values: " + ", ".join(missing), file=sys.stderr)
        return 1

    rest = os.environ["FLINK_REST_ENDPOINT"].rstrip("/")
    org_id = os.environ["FLINK_ORG_ID"].strip()
    env_id = os.environ["FLINK_ENV_ID"].strip()
    auth = _auth_header(os.environ["FLINK_API_KEY"].strip(), os.environ["FLINK_API_SECRET"].strip())
    url: str | None = _statements_url(rest, org_id, env_id) + "?page_size=100"
    names: list[tuple[str, str]] = []
    pages = 0
    while url:
        pages += 1
        if pages > 20:
            print("FAIL: statement list exceeded 20 pages", file=sys.stderr)
            return 1
        code, body = _request("GET", url, auth=auth)
        if code != 200:
            print(f"FAIL: list statements HTTP {code}", file=sys.stderr)
            return 1
        try:
            names.extend(statement_rows(body))
            url = next_page(body, rest)
        except ValueError as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1

    print(f"statements: {len(names)}")
    for name, phase in names:
        print(f"delete {name} phase={phase}")
        delete_statement(rest=rest, org_id=org_id, env_id=env_id, auth=auth, name=name)
    print("statement delete pass complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
