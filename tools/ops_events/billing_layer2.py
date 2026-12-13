#!/usr/bin/env python3
"""Layer 2 — polled Grok Build dashboard snapshot; emit ONLY on delta.

xAI/Grok Build has no billing webhook or public API. Dashboard figures must be
supplied (workflow inputs or grokbuild-dashboard.json). Never emit a heartbeat.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
sys.path.insert(0, str(ROOT / "tools" / "ops_events"))

import ops_events as oe  # noqa: E402
from billing_model import instant_iso, parse_instant  # noqa: E402
from emit import _maybe_publish_kafka  # noqa: E402

EPS_PCT = 0.05
EPS_USD = 0.01


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def _changed(prev: dict[str, Any] | None, cur: dict[str, Any]) -> bool:
    if prev is None:
        return True
    prev_pct = prev.get("included_usage_pct")
    cur_pct = cur.get("included_usage_pct")
    prev_bal = prev.get("credit_grant_balance_usd")
    cur_bal = cur.get("credit_grant_balance_usd")
    pct_changed = (
        prev_pct is None
        or cur_pct is None
        or abs(float(cur_pct) - float(prev_pct)) >= EPS_PCT
    )
    bal_changed = (
        prev_bal is None
        or cur_bal is None
        or abs(float(cur_bal) - float(prev_bal)) >= EPS_USD
    )
    return bool(pct_changed or bal_changed)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--from-file", default="artifacts/ops-events/grokbuild-dashboard.json")
    p.add_argument("--state-file", default="artifacts/ops-events/grokbuild-snapshot-state.json")
    p.add_argument("--included-usage-pct", type=float, default=None)
    p.add_argument("--credit-grant-balance-usd", type=float, default=None)
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "BlakeItOut/agents-running-a-data-mesh-demo"))
    p.add_argument("--actor", default=os.environ.get("GITHUB_ACTOR") or "ops-events-billing")
    p.add_argument("--log-file", default="artifacts/ops-events/ops-events.jsonl")
    p.add_argument("--state-runrate", default="artifacts/ops-events/runrate-state.json")
    p.add_argument("--now", default=None, help="ISO-8601 clock forwarded to the run-rate step")
    p.add_argument("--no-kafka", action="store_true")
    args = p.parse_args(argv)

    cur: dict[str, Any] = {}
    file_data = _load_json(Path(args.from_file))
    if file_data:
        cur.update(file_data)
    if args.included_usage_pct is not None:
        cur["included_usage_pct"] = args.included_usage_pct
    if args.credit_grant_balance_usd is not None:
        cur["credit_grant_balance_usd"] = args.credit_grant_balance_usd

    if "included_usage_pct" not in cur and "credit_grant_balance_usd" not in cur:
        print(
            "NOTICE: no dashboard figures supplied — Layer 2 emits nothing "
            "(silence, not a heartbeat). Grok Build has no billing API.",
            file=sys.stderr,
        )
        return 0

    state_path = Path(args.state_file)
    prev = _load_json(state_path)
    if not _changed(prev, cur):
        print("NOTICE: Layer 2 delta=0 — no billing.grokbuild.usage_snapshot emitted")
        return 0

    moment = parse_instant(args.now)
    event = oe.make_event(
        "billing.grokbuild.usage_snapshot",
        repo=args.repo,
        actor=args.actor,
        source="billing.layer2.dashboard-snapshot",
        occurred_at=instant_iso(moment) if moment is not None else None,
        payload={
            "included_usage_pct": cur.get("included_usage_pct"),
            "credit_grant_balance_usd": cur.get("credit_grant_balance_usd"),
            "sourcing": "snapshot",
            "layer": 2,
            "delivery": "polled",
            "staleness_note": (
                "worst-case: minutes–hours until dashboard figures are supplied; "
                "no Grok Build billing API/webhook"
            ),
            "previous": prev or {},
        },
    )
    log_path = Path(args.log_file)
    oe.append_event_jsonl(log_path, event)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps(
            {
                "included_usage_pct": cur.get("included_usage_pct"),
                "credit_grant_balance_usd": cur.get("credit_grant_balance_usd"),
                "last_event_id": event["event_id"],
                "occurred_at": event["occurred_at"],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"PASS: layer2 usage_snapshot (delta) → {log_path}")
    print(oe.event_json_line(event))
    if not args.no_kafka:
        print(f"NOTICE: kafka={_maybe_publish_kafka(event)}")
    # Event-driven run-rate on Layer 2 delta only.
    rr_argv = [
        "--log-file",
        str(log_path),
        "--state-file",
        args.state_runrate,
        "--trigger",
        "layer2",
        "--repo",
        args.repo,
        "--actor",
        args.actor,
        "--source-event-id",
        event["event_id"],
    ]
    if args.now:
        rr_argv.extend(["--now", args.now])
    if cur.get("included_usage_pct") is not None:
        rr_argv.extend(["--included-usage-pct", str(cur["included_usage_pct"])])
    if cur.get("credit_grant_balance_usd") is not None:
        rr_argv.extend(["--credit-grant-balance-usd", str(cur["credit_grant_balance_usd"])])
    if args.no_kafka:
        rr_argv.append("--no-kafka")
    from billing_runrate import main as runrate_main  # noqa: WPS433

    return runrate_main(rr_argv)


if __name__ == "__main__":
    raise SystemExit(main())
