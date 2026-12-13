#!/usr/bin/env python3
"""Layer 1 — true push: agent self-reports cycle usage (finest-grained billing).

Every emit MUST carry cost_class: operating | build (role determines class;
see STEERING.md). No Grok Build billing API exists — this is the primary stream.

This command is the cycle-completion path. It also emits agent.cycle.started,
agent.cycle.completed, and the run-rate control step. Prefer
`billing_cycle.py complete --caller dispatcher|gardener` when the caller is known.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
sys.path.insert(0, str(ROOT / "tools" / "ops_events"))

import ops_events as oe  # noqa: E402
from billing_cycle import complete_cycle  # noqa: E402
from billing_model import caller_for_cost_class  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tokens-in", type=int, required=True)
    p.add_argument("--tokens-out", type=int, required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--est-cost-usd", type=float, required=True)
    p.add_argument(
        "--role",
        default=os.environ.get("AGENT_ROLE") or "builder",
        help="Agent role (maps to cost_class via STEERING.md / ROLE_COST_CLASS)",
    )
    p.add_argument(
        "--cost-class",
        choices=sorted(oe.COST_CLASSES),
        default=None,
        help="Override cost_class; default derived from --role",
    )
    p.add_argument(
        "--caller",
        choices=["dispatcher", "gardener"],
        default=None,
        help="Who is finishing the cycle. Default follows cost_class.",
    )
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "BlakeItOut/agents-running-a-data-mesh-demo"))
    p.add_argument("--actor", default=os.environ.get("AGENT_ID") or os.environ.get("GITHUB_ACTOR") or "agent")
    p.add_argument("--pr", type=int, default=None)
    p.add_argument("--backlog-item", default=None)
    p.add_argument("--cycle-id", default=None)
    p.add_argument("--occurred-at", default=None)
    p.add_argument("--now", default=None)
    p.add_argument("--log-file", default="artifacts/ops-events/ops-events.jsonl")
    p.add_argument("--state-file", default="artifacts/ops-events/runrate-state.json")
    p.add_argument("--no-kafka", action="store_true")
    args = p.parse_args(argv)

    cost_class = args.cost_class or oe.cost_class_for_role(args.role)
    caller = args.caller or caller_for_cost_class(cost_class)
    complete_cycle(
        caller=caller,
        role=args.role,
        tokens_in=args.tokens_in,
        tokens_out=args.tokens_out,
        model=args.model,
        est_cost_usd=args.est_cost_usd,
        cost_class=cost_class,
        repo=args.repo,
        actor=args.actor,
        pr_number=args.pr,
        backlog_item=args.backlog_item,
        cycle_id=args.cycle_id,
        occurred_at=args.occurred_at or args.now,
        now=args.now or args.occurred_at,
        log_path=Path(args.log_file),
        state_path=Path(args.state_file),
        no_kafka=args.no_kafka,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
