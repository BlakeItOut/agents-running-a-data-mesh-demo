#!/usr/bin/env python3
"""Emit billing.runrate (and below-target escalation) from Layer 1/2 evidence.

Event-driven only: call after every Layer 1 cycle_usage and every Layer 2
usage_snapshot delta. Never on a fixed heartbeat.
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
from emit import _maybe_publish_kafka  # noqa: E402

STATE_DEFAULT = "artifacts/ops-events/runrate-state.json"


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"consecutive_below": 0, "last_variance_pct": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"consecutive_below": 0, "last_variance_pct": None}
    return data if isinstance(data, dict) else {"consecutive_below": 0, "last_variance_pct": None}


def _save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log-file", default="artifacts/ops-events/ops-events.jsonl")
    p.add_argument("--state-file", default=STATE_DEFAULT)
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "BlakeItOut/agents-running-a-data-mesh-demo"))
    p.add_argument("--actor", default=os.environ.get("AGENT_ID") or os.environ.get("GITHUB_ACTOR") or "ops-events-runrate")
    p.add_argument("--trigger", default="layer1", choices=["layer1", "layer2"], help="Which layer triggered this emit")
    p.add_argument("--included-usage-pct", type=float, default=None)
    p.add_argument("--credit-grant-balance-usd", type=float, default=None)
    p.add_argument(
        "--included-allowance-tokens-total",
        type=float,
        default=None,
        help="Total included token allowance when deriving remaining from included_usage_pct",
    )
    p.add_argument("--included-allowance-tokens-remaining", type=float, default=None)
    p.add_argument("--no-kafka", action="store_true")
    args = p.parse_args(argv)

    log_path = Path(args.log_file)
    events = oe.load_events_jsonl(log_path)

    # Prefer latest Layer 2 snapshot figures when CLI args omitted.
    if args.credit_grant_balance_usd is None or args.included_usage_pct is None:
        for ev in reversed(events):
            if ev.get("type") != "billing.grokbuild.usage_snapshot":
                continue
            payload = ev.get("payload") or {}
            if args.included_usage_pct is None and payload.get("included_usage_pct") is not None:
                args.included_usage_pct = float(payload["included_usage_pct"])
            if args.credit_grant_balance_usd is None and payload.get("credit_grant_balance_usd") is not None:
                args.credit_grant_balance_usd = float(payload["credit_grant_balance_usd"])
            break

    fields = oe.compute_runrate(
        events=events,
        included_allowance_tokens_remaining=args.included_allowance_tokens_remaining,
        credit_grant_balance_usd=args.credit_grant_balance_usd,
        included_usage_pct=args.included_usage_pct,
        included_allowance_tokens_total=args.included_allowance_tokens_total,
    )
    fields["trigger"] = args.trigger
    fields["gardener"] = "budget"
    # Runrate is derived; delivery mirrors the triggering layer (push vs polled).
    fields["delivery"] = "push" if args.trigger == "layer1" else "polled"
    fields["layer"] = 1 if args.trigger == "layer1" else 2

    runrate = oe.make_event(
        "billing.runrate",
        repo=args.repo,
        actor=args.actor,
        source=f"billing.runrate.from-{args.trigger}",
        payload=fields,
    )
    oe.append_event_jsonl(log_path, runrate)
    print(f"PASS: billing.runrate variance_pct={fields['variance_pct']}")
    print(oe.event_json_line(runrate))
    if not args.no_kafka:
        print(f"NOTICE: kafka={_maybe_publish_kafka(runrate)}")

    state_path = Path(args.state_file)
    state = _load_state(state_path)
    below = fields["variance_pct"] < 0
    if below:
        state["consecutive_below"] = int(state.get("consecutive_below") or 0) + 1
    else:
        state["consecutive_below"] = 0
    state["last_variance_pct"] = fields["variance_pct"]
    state["last_runrate_event_id"] = runrate["event_id"]
    state["last_occurred_at"] = runrate["occurred_at"]

    if below and int(state["consecutive_below"]) >= 2:
        esc = oe.make_event(
            "billing.runrate_below_target",
            repo=args.repo,
            actor=args.actor,
            source="billing.runrate.escalation",
            payload={
                **fields,
                "consecutive_below": state["consecutive_below"],
                "signal": "launch_more_agents",
                "gardener": "fleet",
                "delivery": "push" if args.trigger == "layer1" else "polled",
                "staleness_note": "two consecutive billing.runrate emissions with variance_pct < 0",
            },
            event_id=f"runrate-below-{runrate['event_id']}",
        )
        oe.append_event_jsonl(log_path, esc)
        print("PASS: billing.runrate_below_target — launch more agents (fleet)")
        print(oe.event_json_line(esc))
        if not args.no_kafka:
            print(f"NOTICE: kafka={_maybe_publish_kafka(esc)}")
        state["last_below_target_event_id"] = esc["event_id"]

    _save_state(state_path, state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
