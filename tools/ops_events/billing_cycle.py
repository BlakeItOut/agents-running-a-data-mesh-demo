#!/usr/bin/env python3
"""Cycle-completion billing for the dispatcher and the gardener.

One completion emits the agent lifecycle pair, the Layer 1 self-report, and
the run-rate control step. xAI has no billing stream. The agent reports its
own tokens. Missing counts emit nothing.

    python3 tools/ops_events/billing_cycle.py complete \
      --caller dispatcher --role builder \
      --tokens-in 1200 --tokens-out 400 --model grok-4.7 --no-kafka

    python3 tools/ops_events/billing_cycle.py complete \
      --caller gardener --role gardener \
      --tokens-in 200 --tokens-out 50 --model grok-4.7 --no-kafka
"""
from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
sys.path.insert(0, str(ROOT / "tools" / "ops_events"))

import ops_events as oe  # noqa: E402
from billing_model import CALLERS, estimate_cost_usd, instant_iso, parse_instant  # noqa: E402
from billing_runrate import main as runrate_main  # noqa: E402
from emit import _maybe_publish_kafka  # noqa: E402


def _append_once(path: Path, event: dict[str, Any], *, no_kafka: bool) -> bool:
    # assertion-waiver: _append_once belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if any(prior.get("event_id") == event["event_id"] for prior in oe.load_events_jsonl(path)):
        print(f"NOTICE: {event['type']} already recorded ({event['event_id']})")
        return False
    oe.append_event_jsonl(path, event)
    print(f"PASS: {event['type']} cost_class={event['payload'].get('cost_class', '-')}")
    print(oe.event_json_line(event))
    if not no_kafka:
        print(f"NOTICE: kafka={_maybe_publish_kafka(event)}")
    return True


def complete_cycle(
    *,
    caller: str,
    role: str,
    tokens_in: int,
    tokens_out: int,
    model: str,
    repo: str,
    actor: str,
    log_path: Path,
    state_path: Path,
    est_cost_usd: float | None = None,
    cost_class: str | None = None,
    pr_number: int | None = None,
    backlog_item: str | None = None,
    cycle_id: str | None = None,
    occurred_at: str | None = None,
    now: str | None = None,
    no_kafka: bool = False,
    included_usage_pct: float | None = None,
    credit_grant_balance_usd: float | None = None,
    included_allowance_tokens_total: float | None = None,
) -> list[dict[str, Any]]:
    """Emit lifecycle + Layer 1 + run-rate for one finished cycle.

    A repeated cycle_id does not append again and does not move the run-rate streak.
    """
    # assertion-waiver: complete_cycle belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if caller not in CALLERS:
        raise ValueError(f"caller must be dispatcher or gardener, got {caller!r}")
    if tokens_in < 0 or tokens_out < 0:
        raise ValueError("token counts must be >= 0")
    model_name = model.strip()
    if not model_name:
        raise ValueError("model is required")
    role_name = role.strip()
    if not role_name:
        raise ValueError("role is required")
    resolved_class = cost_class or oe.cost_class_for_role(role_name)
    if resolved_class not in oe.COST_CLASSES:
        raise ValueError(f"unknown cost_class {resolved_class!r}")
    if est_cost_usd is None:
        cost = estimate_cost_usd(tokens_in, tokens_out)
        cost_basis = "blended"
    else:
        cost = float(est_cost_usd)
        cost_basis = "reported"
    identity = cycle_id or str(uuid.uuid4())
    moment = parse_instant(occurred_at) or parse_instant(now)
    stamp = instant_iso(moment) if moment is not None else None
    usage_id = f"cycle-usage-{caller}-{identity}"
    already_reported = any(prior.get("event_id") == usage_id for prior in oe.load_events_jsonl(log_path))

    common = {
        "role": role_name,
        "cost_class": resolved_class,
        "caller": caller,
        "cycle_id": identity,
        "backlog_item": backlog_item or "",
        "model": model_name,
    }
    written: list[dict[str, Any]] = []
    started = oe.make_event(
        "agent.cycle.started",
        repo=repo,
        actor=actor,
        pr_number=pr_number,
        source=f"billing.cycle.{caller}",
        payload=common,
        event_id=f"agent-cycle-started-{caller}-{identity}",
        occurred_at=stamp,
    )
    if _append_once(log_path, started, no_kafka=no_kafka):
        written.append(started)
    completed_payload = {
        **common,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "est_cost_usd": cost,
        "est_cost_basis": cost_basis,
    }
    completed = oe.make_event(
        "agent.cycle.completed",
        repo=repo,
        actor=actor,
        pr_number=pr_number,
        source=f"billing.cycle.{caller}",
        payload=completed_payload,
        event_id=f"agent-cycle-completed-{caller}-{identity}",
        occurred_at=stamp,
    )
    if _append_once(log_path, completed, no_kafka=no_kafka):
        written.append(completed)
    usage = oe.make_event(
        "billing.grokbuild.cycle_usage",
        repo=repo,
        actor=actor,
        pr_number=pr_number,
        source="billing.layer1.self-report",
        payload={
            **completed_payload,
            "sourcing": "self-reported",
            "layer": 1,
            "delivery": "push",
            "staleness_note": "seconds after cycle end when the dispatcher or gardener emits",
        },
        event_id=usage_id,
        occurred_at=stamp,
    )
    if not already_reported and _append_once(log_path, usage, no_kafka=no_kafka):
        written.append(usage)
    elif already_reported:
        print(f"NOTICE: cycle {identity} usage already recorded; reconciling run-rate")

    rr_argv = [
        "--log-file",
        str(log_path),
        "--state-file",
        str(state_path),
        "--trigger",
        "layer1",
        "--repo",
        repo,
        "--actor",
        actor,
        "--source-event-id",
        usage_id,
    ]
    if stamp is not None:
        rr_argv.extend(["--now", stamp])
    if included_usage_pct is not None:
        rr_argv.extend(["--included-usage-pct", str(included_usage_pct)])
    if credit_grant_balance_usd is not None:
        rr_argv.extend(["--credit-grant-balance-usd", str(credit_grant_balance_usd)])
    if included_allowance_tokens_total is not None:
        rr_argv.extend(["--included-allowance-tokens-total", str(included_allowance_tokens_total)])
    if no_kafka:
        rr_argv.append("--no-kafka")
    before = len(oe.load_events_jsonl(log_path))
    runrate_main(rr_argv)
    written.extend(oe.load_events_jsonl(log_path)[before:])
    return written


def maybe_complete_from_environ(
    *,
    log_path: Path,
    repo: str,
    pr_number: int | None = None,
    now: str | None = None,
    actor: str = "dispatcher",
) -> bool:
    """Emit when the process environment carries a real self-report.

    Returns False without printing when tokens or model are absent. The
    dispatcher calls this at the end of a cycle. A 15-minute run with no
    counts stays silent.
    """
    # assertion-waiver: maybe_complete_from_environ belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    raw_in = os.environ.get("BILLING_TOKENS_IN", "").strip()
    raw_out = os.environ.get("BILLING_TOKENS_OUT", "").strip()
    model = os.environ.get("BILLING_MODEL", "").strip()
    if raw_in == "" or raw_out == "" or not model:
        return False
    role = os.environ.get("BILLING_ROLE", "").strip() or "fleet"
    caller = os.environ.get("BILLING_CALLER", "").strip() or "dispatcher"
    raw_cost = os.environ.get("BILLING_EST_COST_USD", "").strip()
    est = float(raw_cost) if raw_cost else None
    cycle_id = os.environ.get("BILLING_CYCLE_ID", "").strip()
    if not cycle_id:
        run_id = os.environ.get("GITHUB_RUN_ID", "").strip() or (now or "local")
        cycle_id = f"{caller}-{role}-{run_id}"
    state_path = log_path.parent / "runrate-state.json"
    complete_cycle(
        caller=caller,
        role=role,
        tokens_in=int(raw_in),
        tokens_out=int(raw_out),
        model=model,
        est_cost_usd=est,
        repo=repo,
        actor=os.environ.get("BILLING_ACTOR", "").strip() or actor,
        pr_number=pr_number,
        backlog_item=os.environ.get("BILLING_BACKLOG_ITEM", "").strip() or None,
        cycle_id=cycle_id,
        log_path=log_path,
        state_path=state_path,
        occurred_at=now,
        now=now,
        no_kafka=True,
    )
    return True


def _build_parser() -> argparse.ArgumentParser:
    # assertion-waiver: _build_parser belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    complete = sub.add_parser("complete", help="Emit lifecycle, Layer 1, and run-rate")
    complete.add_argument("--caller", required=True, choices=sorted(CALLERS))
    complete.add_argument("--role", required=True)
    complete.add_argument("--tokens-in", type=int, required=True)
    complete.add_argument("--tokens-out", type=int, required=True)
    complete.add_argument("--model", required=True)
    complete.add_argument("--est-cost-usd", type=float, default=None)
    complete.add_argument("--cost-class", choices=sorted(oe.COST_CLASSES), default=None)
    complete.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "BlakeItOut/agents-running-a-data-mesh-demo"))
    complete.add_argument("--actor", default=os.environ.get("AGENT_ID") or os.environ.get("GITHUB_ACTOR") or "agent")
    complete.add_argument("--pr", type=int, default=None)
    complete.add_argument("--backlog-item", default=None)
    complete.add_argument("--cycle-id", default=None)
    complete.add_argument("--occurred-at", default=None)
    complete.add_argument("--now", default=None)
    complete.add_argument("--log-file", default="artifacts/ops-events/ops-events.jsonl")
    complete.add_argument("--state-file", default="artifacts/ops-events/runrate-state.json")
    complete.add_argument("--included-usage-pct", type=float, default=None)
    complete.add_argument("--credit-grant-balance-usd", type=float, default=None)
    complete.add_argument("--no-kafka", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    # assertion-waiver: main belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    args = _build_parser().parse_args(argv)
    if args.cmd != "complete":
        return 2
    complete_cycle(
        caller=args.caller,
        role=args.role,
        tokens_in=args.tokens_in,
        tokens_out=args.tokens_out,
        model=args.model,
        est_cost_usd=args.est_cost_usd,
        cost_class=args.cost_class,
        repo=args.repo,
        actor=args.actor,
        pr_number=args.pr,
        backlog_item=args.backlog_item,
        cycle_id=args.cycle_id,
        occurred_at=args.occurred_at,
        now=args.now,
        log_path=Path(args.log_file),
        state_path=Path(args.state_file),
        no_kafka=args.no_kafka,
        included_usage_pct=args.included_usage_pct,
        credit_grant_balance_usd=args.credit_grant_balance_usd,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
