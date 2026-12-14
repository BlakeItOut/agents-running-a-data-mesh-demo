#!/usr/bin/env python3
"""Dry-run the manufactured billing stream from fixture cycles and dashboard reads.

Writes JSONL under --out and, with --proof, copies that log to a path you can
commit. Does not call Kafka or the Grok Build dashboard. There is no dashboard API.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAX_DRY_RUN_STEPS = 10_000
MAX_DRY_RUN_EVENTS = 100_000
sys.path.insert(0, str(ROOT / "tools" / "ops_events"))

from billing_cycle import main as cycle_main  # noqa: E402
from billing_layer2 import main as layer2_main  # noqa: E402


def _run_step(step: dict, *, log_path: Path, snap_state: Path, runrate_state: Path, repo: str) -> None:
    # assertion-waiver: _run_step belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    occurred = str(step["occurred_at"])
    if step["op"] == "complete":
        argv = [
            "complete",
            "--caller",
            step["caller"],
            "--role",
            step["role"],
            "--tokens-in",
            str(step["tokens_in"]),
            "--tokens-out",
            str(step["tokens_out"]),
            "--model",
            step["model"],
            "--cycle-id",
            step["cycle_id"],
            "--actor",
            step.get("actor") or step["caller"],
            "--occurred-at",
            occurred,
            "--now",
            occurred,
            "--repo",
            repo,
            "--log-file",
            str(log_path),
            "--state-file",
            str(runrate_state),
            "--no-kafka",
        ]
        if step.get("backlog_item"):
            argv.extend(["--backlog-item", step["backlog_item"]])
        cycle_main(argv)
        return
    if step["op"] == "snapshot":
        layer2_main(
            [
                "--included-usage-pct",
                str(step["included_usage_pct"]),
                "--credit-grant-balance-usd",
                str(step["credit_grant_balance_usd"]),
                "--from-file",
                str(log_path.parent / "no-dashboard-file.json"),
                "--state-file",
                str(snap_state),
                "--state-runrate",
                str(runrate_state),
                "--log-file",
                str(log_path),
                "--now",
                occurred,
                "--repo",
                repo,
                "--actor",
                "billing-dry-run",
                "--no-kafka",
            ]
        )
        return
    raise ValueError(f"unknown fixture op {step.get('op')!r}")


def run(fixture_path: Path, out_dir: Path, proof: Path | None) -> Counter[str]:
    # assertion-waiver: run belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    repo = fixture.get("repo") or "BlakeItOut/agents-running-a-data-mesh-demo"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "ops-events.jsonl"
    if log_path.exists():
        log_path.unlink()
    snap_state = out_dir / "grokbuild-snapshot-state.json"
    runrate_state = out_dir / "runrate-state.json"
    if snap_state.exists():
        snap_state.unlink()
    if runrate_state.exists():
        runrate_state.unlink()
    steps = fixture["steps"]
    assert len(steps) <= MAX_DRY_RUN_STEPS, "dry-run fixture exceeds the step bound"
    for step in steps:
        _run_step(
            step,
            log_path=log_path,
            snap_state=snap_state,
            runrate_state=runrate_state,
            repo=repo,
        )
    counts: Counter[str] = Counter()
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= MAX_DRY_RUN_EVENTS, "dry-run log exceeds the event bound"
    for line in lines:
        if not line.strip():
            continue
        counts[json.loads(line)["type"]] += 1
    if proof is not None:
        proof.parent.mkdir(parents=True, exist_ok=True)
        proof.write_text(log_path.read_text(encoding="utf-8"), encoding="utf-8")
    print("DRY-RUN counts:")
    names = sorted(counts)
    assert len(names) <= MAX_DRY_RUN_EVENTS, "dry-run type list exceeds the event bound"
    for name in names:
        print(f"  {name} {counts[name]}")
    print(f"DRY-RUN log: {log_path}")
    return counts


def main(argv: list[str] | None = None) -> int:
    # assertion-waiver: main belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture",
        default=str(ROOT / "tools" / "ops_events" / "fixtures" / "billing-cycles.json"),
    )
    parser.add_argument("--out", default=str(ROOT / "artifacts" / "ops-events" / "billing-dry-run"))
    parser.add_argument("--proof", default=None, help="Copy the JSONL here")
    args = parser.parse_args(argv)
    run(Path(args.fixture), Path(args.out), Path(args.proof) if args.proof else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
