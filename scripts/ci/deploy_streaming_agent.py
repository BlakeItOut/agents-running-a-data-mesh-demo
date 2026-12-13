#!/usr/bin/env python3
"""Deploy the Detroit Transit Live Streaming Agent via the Flink Statements API.

SQL files live under flink/agents/. One statement per file. The first line is
the statement name (`-- detroit-transit-...`).

Idempotent: a statement that is already RUNNING or COMPLETED is left in place
unless its name is passed to --recreate. INSERT statements set sql.state-ttl
so changelog correction state does not grow for the life of the pool.

Does not print API keys.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "ci"))

import deploy_flink_statements_api as flink  # noqa: E402

SQL_DIR = REPO_ROOT / "flink" / "agents"

# (filename, phase that means success)
ORDER: tuple[tuple[str, str], ...] = (
    ("01_create_model.sql", "COMPLETED"),
    ("02_drop_agent.sql", "COMPLETED"),
    ("03_create_agent.sql", "COMPLETED"),
    ("04_create_insight_input.sql", "COMPLETED"),
    ("05_copy_enriched.sql", "RUNNING"),
    ("06_create_insights.sql", "COMPLETED"),
    ("07_run_vehicle_agent.sql", "RUNNING"),
    ("08_create_alerts_view.sql", "COMPLETED"),
    ("09_run_alert_agent.sql", "RUNNING"),
)

# Always replace these so prompt/SQL edits apply. They are short DDL.
ALWAYS_RECREATE = frozenset(
    {
        "detroit-transit-drop-live-agent",
        "detroit-transit-create-live-agent",
    }
)


def _load(path: Path) -> tuple[str, str]:
    name = flink._statement_name(path)
    sql = flink._strip_sql_comments(path.read_text(encoding="utf-8")).strip()
    if sql.endswith(";"):
        sql = sql[:-1].strip()
    return name, sql


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql-dir", type=Path, default=SQL_DIR)
    parser.add_argument("--rest-endpoint", default=os.environ.get("FLINK_REST_ENDPOINT", ""))
    parser.add_argument("--org-id", default=os.environ.get("FLINK_ORG_ID", ""))
    parser.add_argument("--env-id", default=os.environ.get("FLINK_ENV_ID", ""))
    parser.add_argument("--compute-pool-id", default=os.environ.get("FLINK_COMPUTE_POOL_ID", ""))
    parser.add_argument("--principal-id", default=os.environ.get("FLINK_PRINCIPAL_ID", ""))
    parser.add_argument("--api-key", default=os.environ.get("FLINK_API_KEY", ""))
    parser.add_argument("--api-secret", default=os.environ.get("FLINK_API_SECRET", ""))
    parser.add_argument("--catalog", default=os.environ.get("FLINK_CATALOG_NAME", "detroit-transit-mesh"))
    parser.add_argument("--database", default=os.environ.get("FLINK_DATABASE_NAME", "detroit-transit-cluster"))
    parser.add_argument("--timeout-seconds", type=int, default=180)
    parser.add_argument("--state-ttl", default="6 h", help="sql.state-ttl on INSERT statements")
    parser.add_argument(
        "--recreate",
        action="append",
        default=[],
        help="Statement name to delete and create again. Repeatable.",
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

    auth = flink._auth_header(args.api_key, args.api_secret)
    recreate = set(args.recreate) | set(ALWAYS_RECREATE)
    results: dict[str, str] = {}

    for filename, want in ORDER:
        path = args.sql_dir / filename
        if not path.is_file():
            raise SystemExit(f"missing {path}")
        name, sql = _load(path)
        get_code, get_body = flink._request(
            "GET",
            flink._statements_url(args.rest_endpoint, args.org_id, args.env_id, name),
            auth=auth,
        )
        if get_code == 200 and name not in recreate:
            phase = flink._phase(get_body)
            if (want == "RUNNING" and phase == "RUNNING") or (
                want == "COMPLETED" and phase == "COMPLETED"
            ):
                print(f"keep: {name} phase={phase}", flush=True)
                results[name] = phase
                continue
        if get_code == 200:
            _delete_and_wait(args, auth, name)

        # INSERT statements carry a state TTL. DDL must not, or the API rejects it.
        # The helper create_statement does not take extra properties, so call it
        # and rely on the SQL STATE_TTL hint for inserts. sql.state-ttl is set
        # by posting through create_statement's properties only when we wrap it.
        phase, detail = _create_with_ttl(
            args,
            auth,
            name=name,
            sql=sql,
            state_ttl=args.state_ttl if sql.lstrip().upper().startswith("INSERT") else None,
        )
        print(f"created: {name} phase={phase} detail={detail[:180]}", flush=True)
        if phase in ("FAILED", "FAILING") and "does not exist" not in (detail or ""):
            raise SystemExit(f"statement {name} failed immediately: {detail}")

        deadline = time.monotonic() + args.timeout_seconds
        last = phase
        last_detail = detail
        while time.monotonic() < deadline:
            if (want == "RUNNING" and last == "RUNNING") or (
                want == "COMPLETED" and last == "COMPLETED"
            ):
                break
            if "does not exist" in (last_detail or "") and want == "RUNNING":
                print(f"retry {name}: catalog not visible yet", flush=True)
                time.sleep(5)
                phase, last_detail = _create_with_ttl(
                    args,
                    auth,
                    name=name,
                    sql=sql,
                    state_ttl=args.state_ttl if sql.lstrip().upper().startswith("INSERT") else None,
                    replace=True,
                )
                last = phase
                continue
            if last in ("FAILED", "FAILING"):
                raise SystemExit(f"statement {name} failed: {last_detail}")
            time.sleep(3)
            code, body = flink._request(
                "GET",
                flink._statements_url(args.rest_endpoint, args.org_id, args.env_id, name),
                auth=auth,
            )
            last = flink._phase(body) if code == 200 else f"HTTP_{code}"
            last_detail = flink._detail(body)
        else:
            raise SystemExit(f"timeout waiting for {name}: last={last} detail={last_detail[:240]}")
        print(f"OK {name} phase={last}", flush=True)
        results[name] = last

    print("deploy_results=" + json.dumps(results, sort_keys=True), flush=True)
    return 0


def _delete_and_wait(args, auth: str, name: str, timeout: float = 60.0) -> None:
    """DELETE is async (HTTP 202). Wait until GET is 404 before creating the name again."""
    flink.delete_statement(
        rest=args.rest_endpoint,
        org_id=args.org_id,
        env_id=args.env_id,
        auth=auth,
        name=name,
    )
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        code, _body = flink._request(
            "GET",
            flink._statements_url(args.rest_endpoint, args.org_id, args.env_id, name),
            auth=auth,
        )
        if code == 404:
            return
        time.sleep(2)
    raise SystemExit(f"timed out waiting for statement {name} to finish deleting")


def _create_with_ttl(args, auth: str, *, name: str, sql: str, state_ttl: str | None, replace: bool = False):
    """Create one statement. INSERT gets sql.state-ttl when the API accepts it."""
    if replace:
        _delete_and_wait(args, auth, name)
    # First try with ttl property for inserts. On a 400 that mentions the
    # property, retry without it. create_statement raises on failure, so do
    # the POST here.
    properties = {
        "sql.current-catalog": args.catalog,
        "sql.current-database": args.database,
    }
    if state_ttl:
        properties["sql.state-ttl"] = state_ttl
    spec = {
        "statement": sql,
        "compute_pool_id": args.compute_pool_id,
        "properties": properties,
        "stopped": False,
    }
    if args.principal_id:
        spec["principal"] = args.principal_id
    body = {
        "name": name,
        "organization_id": args.org_id,
        "environment_id": args.env_id,
        "spec": spec,
    }
    code, resp = flink._request(
        "POST",
        flink._statements_url(args.rest_endpoint, args.org_id, args.env_id),
        auth=auth,
        body=body,
    )
    if code in (200, 201, 202):
        return flink._phase(resp), flink._detail(resp)
    detail = flink._detail(resp) or f"http_{code}"
    if state_ttl and code in (400, 422):
        print(f"retry {name} without sql.state-ttl ({detail[:160]})", flush=True)
        return _create_with_ttl(args, auth, name=name, sql=sql, state_ttl=None, replace=False)
    raise SystemExit(f"failed to create statement {name}: HTTP {code} detail={detail[:400]}")


if __name__ == "__main__":
    raise SystemExit(main())
