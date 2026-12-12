#!/usr/bin/env python3
"""Layer 1 — true push: agent self-reports cycle usage (finest-grained billing).

No Grok Build billing API exists. This is the primary billing stream.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
sys.path.insert(0, str(ROOT / "tools" / "ops_events"))

import ops_events as oe  # noqa: E402
from emit import _maybe_publish_kafka  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tokens-in", type=int, required=True)
    p.add_argument("--tokens-out", type=int, required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--est-cost-usd", type=float, required=True)
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "BlakeItOut/agents-running-a-data-mesh-demo"))
    p.add_argument("--actor", default=os.environ.get("AGENT_ID") or os.environ.get("GITHUB_ACTOR") or "agent")
    p.add_argument("--pr", type=int, default=None)
    p.add_argument("--log-file", default="artifacts/ops-events/ops-events.jsonl")
    p.add_argument("--no-kafka", action="store_true")
    args = p.parse_args(argv)

    event = oe.make_event(
        "billing.grokbuild.cycle_usage",
        repo=args.repo,
        actor=args.actor,
        pr_number=args.pr,
        source="billing.layer1.self-report",
        payload={
            "tokens_in": args.tokens_in,
            "tokens_out": args.tokens_out,
            "model": args.model,
            "est_cost_usd": args.est_cost_usd,
            "sourcing": "self-reported",
            "layer": 1,
            "delivery": "push",
            "staleness_note": "seconds after cycle end when agent emits",
        },
    )
    path = Path(args.log_file)
    oe.append_event_jsonl(path, event)
    print(f"PASS: layer1 cycle_usage → {path}")
    print(oe.event_json_line(event))
    if not args.no_kafka:
        print(f"NOTICE: kafka={_maybe_publish_kafka(event)}")
    # Event-driven run-rate recompute (token run rate first) — not a heartbeat.
    rr_argv = ["--log-file", str(path), "--trigger", "layer1", "--repo", args.repo, "--actor", args.actor]
    if args.no_kafka:
        rr_argv.append("--no-kafka")
    from billing_runrate import main as runrate_main  # noqa: WPS433

    return runrate_main(rr_argv)


if __name__ == "__main__":
    raise SystemExit(main())
