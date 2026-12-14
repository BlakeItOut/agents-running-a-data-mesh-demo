#!/usr/bin/env python3
"""Create Flink SQL statements via the Confluent Flink Statements REST API.

Reads SQL files under flink/sql/ in dependency order, POSTs each statement to
the Flink REST endpoint using credentials loaded from the terraform-state
artifact (never prints key/secret values).

Idempotent: if a statement already exists (HTTP 409 / already exists), it is
treated as success and the existing resource is left alone.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SQL_DIR = REPO_ROOT / "flink" / "sql"

# Dependency order: dim + stream DDL first, then continuous enrichment INSERT.
ORDER = (
    "01a_create_dim_gtfs_routes.sql",
    "01b_create_dim_gtfs_stops.sql",
    "01c_dim_gtfs_routes_view.sql",           # typed VIEW over inferred dim topic
    "01d_dim_gtfs_stops_view.sql",
    "01e0_drop_route_stop_cell_view.sql",
    "01e_dim_gtfs_route_stop_cell_view.sql",  # route|cell → nearest stop
    "02a_create_raw_vehicle_positions.sql",  # typed VIEW over inferred raw topic
    "03_enrich_vehicle_positions.sql",       # CREATE OR ALTER MATERIALIZED TABLE
)

TERMINAL_OK = frozenset({"RUNNING", "COMPLETED"})
TERMINAL_BAD = frozenset({"FAILED", "FAILING", "DELETING"})


def _strip_sql_comments(text: str) -> str:
    lines = []
    for line in text.splitlines():
        if re.match(r"^\s*--", line):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _statement_name(path: Path) -> str:
    first = path.read_text(encoding="utf-8").splitlines()[0] if path.stat().st_size else ""
    if first.startswith("-- detroit-transit"):
        return first[2:].strip()
    return path.stem.replace("_", "-")


def _auth_header(api_key: str, api_secret: str) -> str:
    token = base64.b64encode(f"{api_key}:{api_secret}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def _request(
    method: str,
    url: str,
    *,
    auth: str,
    body: dict | None = None,
    timeout: float = 60.0,
) -> tuple[int, dict | str]:
    data = None
    headers = {
        "Authorization": auth,
        "Accept": "application/json",
    }
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            if not raw:
                return resp.status, {}
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            parsed: dict | str = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = raw
        return exc.code, parsed


def _statements_url(rest: str, org_id: str, env_id: str, name: str | None = None) -> str:
    base = f"{rest.rstrip('/')}/sql/v1/organizations/{org_id}/environments/{env_id}/statements"
    if name:
        return f"{base}/{name}"
    return base


def _phase(payload: dict | str) -> str:
    if not isinstance(payload, dict):
        return "UNKNOWN"
    status = payload.get("status") or {}
    if isinstance(status, dict):
        phase = status.get("phase")
        if isinstance(phase, str) and phase:
            return phase
    return "UNKNOWN"


def _detail(payload: dict | str) -> str:
    if not isinstance(payload, dict):
        return str(payload)[:500]
    status = payload.get("status") or {}
    if isinstance(status, dict):
        detail = status.get("detail")
        if isinstance(detail, str) and detail.strip():
            return detail.strip()
    errors = payload.get("errors")
    if errors:
        return json.dumps(errors)[:500]
    return ""


def delete_statement(
    *,
    rest: str,
    org_id: str,
    env_id: str,
    auth: str,
    name: str,
) -> None:
    code, body = _request("DELETE", _statements_url(rest, org_id, env_id, name), auth=auth)
    if code in (200, 202, 204, 404):
        print(f"deleted: {name} http={code}", flush=True)
        return
    raise SystemExit(f"failed to delete statement {name}: HTTP {code} detail={_detail(body)}")


def create_statement(
    *,
    rest: str,
    org_id: str,
    env_id: str,
    auth: str,
    name: str,
    sql: str,
    compute_pool_id: str,
    principal_id: str | None,
    catalog: str,
    database: str,
) -> tuple[str, str]:
    """Return (phase_or_action, detail)."""
    get_code, get_body = _request("GET", _statements_url(rest, org_id, env_id, name), auth=auth)
    if get_code == 200:
        phase = _phase(get_body)
        print(f"exists: {name} phase={phase}", flush=True)
        # Keep successful dim DDL / VIEW (IF NOT EXISTS). Recreate enrich and
        # anything FAILED/STOPPED so SQL fixes apply. Do not DROP VIEW objects
        # via statement churn when they already COMPLETED.
        is_stable_ddl = name.startswith("detroit-transit-dim-") or name.endswith(
            "-view"
        )
        if is_stable_ddl and phase in TERMINAL_OK:
            return phase, _detail(get_body)
        print(f"recreate: deleting {name} (phase={phase})", flush=True)
        delete_statement(
            rest=rest, org_id=org_id, env_id=env_id, auth=auth, name=name
        )
        time.sleep(3)

    spec: dict = {
        "statement": sql,
        "compute_pool_id": compute_pool_id,
        "properties": {
            "sql.current-catalog": catalog,
            "sql.current-database": database,
        },
        "stopped": False,
    }
    if principal_id:
        spec["principal"] = principal_id

    body = {
        "name": name,
        "organization_id": org_id,
        "environment_id": env_id,
        "spec": spec,
    }
    code, resp = _request("POST", _statements_url(rest, org_id, env_id), auth=auth, body=body)
    if code in (200, 201, 202):
        phase = _phase(resp) if isinstance(resp, dict) else "PENDING"
        print(f"created: {name} phase={phase}", flush=True)
        return phase, _detail(resp)
    if code == 409:
        print(f"conflict(exists): {name}", flush=True)
        return "EXISTS", _detail(resp)
    detail = _detail(resp) or f"http_{code}"
    print(f"ERROR create {name}: http={code} detail={detail}", file=sys.stderr, flush=True)
    raise SystemExit(f"failed to create statement {name}: HTTP {code}")


def wait_statement(
    *,
    rest: str,
    org_id: str,
    env_id: str,
    auth: str,
    name: str,
    want_running: bool,
    timeout_seconds: int,
    poll_seconds: float,
) -> str:
    deadline = time.monotonic() + timeout_seconds
    last = "UNKNOWN"
    detail = ""
    while time.monotonic() < deadline:
        code, body = _request("GET", _statements_url(rest, org_id, env_id, name), auth=auth)
        if code == 404:
            last = "NOT_FOUND"
            detail = "statement not found"
        elif code != 200:
            last = f"HTTP_{code}"
            detail = _detail(body)
        else:
            last = _phase(body)
            detail = _detail(body)
            if last in TERMINAL_BAD:
                print(f"FAIL {name} phase={last} detail={detail}", flush=True)
                raise SystemExit(f"statement {name} failed: phase={last} detail={detail}")
            if want_running and last == "RUNNING":
                print(f"OK {name} phase=RUNNING", flush=True)
                return last
            if (not want_running) and last == "COMPLETED":
                print(f"OK {name} phase={last}", flush=True)
                return last
        print(f"wait {name} phase={last}", flush=True)
        time.sleep(poll_seconds)
    raise SystemExit(
        f"timeout waiting for {name}: last_phase={last} detail={detail} "
        f"timeout_seconds={timeout_seconds}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql-dir", type=Path, default=DEFAULT_SQL_DIR)
    parser.add_argument("--rest-endpoint", default=os.environ.get("FLINK_REST_ENDPOINT", ""))
    parser.add_argument("--org-id", default=os.environ.get("FLINK_ORG_ID", ""))
    parser.add_argument("--env-id", default=os.environ.get("FLINK_ENV_ID", ""))
    parser.add_argument("--compute-pool-id", default=os.environ.get("FLINK_COMPUTE_POOL_ID", ""))
    parser.add_argument("--principal-id", default=os.environ.get("FLINK_PRINCIPAL_ID", ""))
    parser.add_argument("--api-key", default=os.environ.get("FLINK_API_KEY", ""))
    parser.add_argument("--api-secret", default=os.environ.get("FLINK_API_SECRET", ""))
    parser.add_argument(
        "--catalog",
        default=os.environ.get("FLINK_CATALOG_NAME", "detroit-transit-mesh"),
    )
    parser.add_argument(
        "--database",
        default=os.environ.get("FLINK_DATABASE_NAME", "detroit-transit-cluster"),
    )
    parser.add_argument(
        "--enrich-name",
        default=os.environ.get(
            "FLINK_ENRICH_STATEMENT_NAME", "detroit-transit-enrich-vehicle-positions"
        ),
    )
    parser.add_argument("--timeout-seconds", type=int, default=600)
    parser.add_argument("--poll-seconds", type=float, default=10.0)
    parser.add_argument(
        "--skip-wait",
        action="store_true",
        help="Create only; do not poll for RUNNING/COMPLETED",
    )
    parser.add_argument(
        "--results-out",
        type=Path,
        default=None,
        help="Optional JSON file with per-statement final phases (non-secret)",
    )
    args = parser.parse_args(argv)

    missing = [
        name
        for name, val in (
            ("FLINK_REST_ENDPOINT", args.rest_endpoint),
            ("FLINK_ORG_ID", args.org_id),
            ("FLINK_ENV_ID", args.env_id),
            ("FLINK_COMPUTE_POOL_ID", args.compute_pool_id),
            ("FLINK_API_KEY", args.api_key),
            ("FLINK_API_SECRET", args.api_secret),
        )
        if not val
    ]
    if missing:
        raise SystemExit(f"missing required Flink config: {', '.join(missing)}")

    auth = _auth_header(args.api_key, args.api_secret)
    results: dict[str, str] = {}

    for filename in ORDER:
        path = args.sql_dir / filename
        if not path.is_file():
            print(f"SKIP missing {filename}", flush=True)
            continue
        sql = _strip_sql_comments(path.read_text(encoding="utf-8"))
        if not sql:
            print(f"SKIP empty {filename}", flush=True)
            continue
        name = _statement_name(path)
        create_statement(
            rest=args.rest_endpoint,
            org_id=args.org_id,
            env_id=args.env_id,
            auth=auth,
            name=name,
            sql=sql,
            compute_pool_id=args.compute_pool_id,
            principal_id=args.principal_id or None,
            catalog=args.catalog,
            database=args.database,
        )
        if args.skip_wait:
            results[name] = "CREATED_OR_EXISTS"
            continue
        want_running = name == args.enrich_name
        phase = wait_statement(
            rest=args.rest_endpoint,
            org_id=args.org_id,
            env_id=args.env_id,
            auth=auth,
            name=name,
            want_running=want_running,
            timeout_seconds=args.timeout_seconds,
            poll_seconds=args.poll_seconds,
        )
        results[name] = phase

    if args.results_out:
        args.results_out.parent.mkdir(parents=True, exist_ok=True)
        args.results_out.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")

    # Final enrich gate
    enrich = args.enrich_name
    if enrich in results and results[enrich] != "RUNNING" and not args.skip_wait:
        raise SystemExit(f"enrich statement not RUNNING: {enrich}={results.get(enrich)}")
    print(f"deploy_results={json.dumps(results, sort_keys=True)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
