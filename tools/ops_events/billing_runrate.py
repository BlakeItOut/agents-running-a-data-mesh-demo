#!/usr/bin/env python3
"""Emit billing.runrate (+ below-target / operating_overrun / build_envelope_exhausted).

Event-driven only: call after every Layer 1 cycle_usage and every Layer 2
usage_snapshot delta. Never on a fixed heartbeat.

Run-rate figures are split by cost_class (operating vs build) plus combined.
Fleet governor targets the BUILD envelope; operating reserve is protected.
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
from billing_model import advance_control, instant_iso, parse_instant  # noqa: E402
from emit import _maybe_publish_kafka  # noqa: E402

STATE_DEFAULT = "artifacts/ops-events/runrate-state.json"


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"consecutive_below": 0, "last_variance_pct": None, "build_exhausted_emitted": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"consecutive_below": 0, "last_variance_pct": None, "build_exhausted_emitted": False}
    return data if isinstance(data, dict) else {"consecutive_below": 0, "last_variance_pct": None}


def _save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _already(log_path: Path, event_id: str | None) -> bool:
    # assertion-waiver: _already belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if not event_id:
        return False
    return any(ev.get("event_id") == event_id for ev in oe.load_events_jsonl(log_path))


def _emit(log_path: Path, event: dict[str, Any], *, no_kafka: bool) -> None:
    oe.append_event_jsonl(log_path, event)
    print(oe.event_json_line(event))
    if not no_kafka:
        print(f"NOTICE: kafka={_maybe_publish_kafka(event)}")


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
    p.add_argument("--now", default=None, help="ISO-8601 clock for hours_to_deadline and the 1h window")
    p.add_argument(
        "--source-event-id",
        default=None,
        help="Id of the Layer 1 or Layer 2 event that triggered this run-rate (idempotency)",
    )
    p.add_argument("--no-kafka", action="store_true")
    args = p.parse_args(argv)

    log_path = Path(args.log_file)
    runrate_id = f"runrate-{args.trigger}-{args.source_event_id}" if args.source_event_id else None
    if _already(log_path, runrate_id):
        print(f"NOTICE: billing.runrate already recorded for {args.source_event_id}")
        return 0
    moment = parse_instant(args.now)
    events = oe.load_events_jsonl(log_path)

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
        now=moment,
    )
    fields["trigger"] = args.trigger
    fields["gardener"] = "budget"
    fields["delivery"] = "push" if args.trigger == "layer1" else "polled"
    fields["layer"] = 1 if args.trigger == "layer1" else 2

    occurred = instant_iso(moment) if moment is not None else None
    runrate = oe.make_event(
        "billing.runrate",
        repo=args.repo,
        actor=args.actor,
        source=f"billing.runrate.from-{args.trigger}",
        payload=fields,
        event_id=runrate_id,
        occurred_at=occurred,
    )
    print(
        f"PASS: billing.runrate build_variance_pct={fields['variance_pct']} "
        f"op_reserve={fields['operating_reserve_tokens']} "
        f"build_envelope={fields['build_envelope_tokens']}"
    )
    _emit(log_path, runrate, no_kafka=args.no_kafka)

    state_path = Path(args.state_file)
    state = _load_state(state_path)
    kinds, state = advance_control(fields, state)
    state["last_runrate_event_id"] = runrate["event_id"]
    state["last_occurred_at"] = runrate["occurred_at"]

    if "billing.runrate_below_target" in kinds:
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
                "delivery": fields["delivery"],
                "staleness_note": (
                    "two consecutive billing.runrate emissions with build variance_pct < 0 "
                    "(vs build envelope required rate)"
                ),
            },
            event_id=f"runrate-below-{runrate['event_id']}",
            occurred_at=occurred,
        )
        print("PASS: billing.runrate_below_target — launch more build agents (fleet)")
        _emit(log_path, esc, no_kafka=args.no_kafka)
        state["last_below_target_event_id"] = esc["event_id"]

    if "billing.operating_overrun" in kinds:
        overrun = oe.make_event(
            "billing.operating_overrun",
            repo=args.repo,
            actor=args.actor,
            source="billing.runrate.operating-overrun",
            payload={
                **fields,
                "signal": "operating_ahead_of_reserve",
                "gardener": "budget",
                "delivery": fields["delivery"],
                "staleness_note": "operating tokens/hour exceeds operating_reserve / hours_to_deadline",
            },
            event_id=f"operating-overrun-{runrate['event_id']}",
            occurred_at=occurred,
        )
        print("PASS: billing.operating_overrun — operating burn ahead of reserve trajectory")
        _emit(log_path, overrun, no_kafka=args.no_kafka)
        state["last_operating_overrun_event_id"] = overrun["event_id"]

    if "billing.build_envelope_exhausted" in kinds:
        exhausted = oe.make_event(
            "billing.build_envelope_exhausted",
            repo=args.repo,
            actor=args.actor,
            source="billing.runrate.build-exhausted",
            payload={
                **fields,
                "signal": "build_complete_or_hold",
                "gardener": "fleet",
                "delivery": fields["delivery"],
                "staleness_note": (
                    "build envelope hit zero — expected near deadline; completion signal, not an alarm. "
                    "Operating reserve remains protected for Sunday verification/submission."
                ),
            },
            event_id=f"build-exhausted-{runrate['event_id']}",
            occurred_at=occurred,
        )
        print("PASS: billing.build_envelope_exhausted — completion signal (not an alarm)")
        _emit(log_path, exhausted, no_kafka=args.no_kafka)
        state["last_build_exhausted_event_id"] = exhausted["event_id"]

    _save_state(state_path, state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
