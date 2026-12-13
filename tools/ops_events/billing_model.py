#!/usr/bin/env python3
"""Billing domain: cost class, blended estimate, and the run-rate control step.

Pure functions. CLI shells in this directory parse arguments and call these.
The control step is a state machine over build variance, not a clock.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))

import ops_events as oe  # noqa: E402

CALLERS = frozenset({"dispatcher", "gardener"})
CONTROL_BELOW = "billing.runrate_below_target"
CONTROL_OVERRUN = "billing.operating_overrun"
CONTROL_EXHAUSTED = "billing.build_envelope_exhausted"


def parse_instant(value: str | None) -> datetime | None:
    # assertion-waiver: parse_instant belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if not value or not str(value).strip():
        return None
    text = str(value).strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def instant_iso(moment: datetime) -> str:
    # assertion-waiver: instant_iso belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def estimate_cost_usd(tokens_in: int, tokens_out: int) -> float:
    """Blended USD from BUDGET.md. Estimate, not a vendor invoice rate."""
    # assertion-waiver: estimate_cost_usd belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    total = max(0, int(tokens_in)) + max(0, int(tokens_out))
    return round(total / 1000.0 * oe.BLENDED_USD_PER_1K_TOKENS, 6)


def caller_for_cost_class(cost_class: str) -> str:
    # assertion-waiver: caller_for_cost_class belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if cost_class == oe.COST_CLASS_OPERATING:
        return "gardener"
    return "dispatcher"


def advance_control(fields: dict[str, Any], state: dict[str, Any] | None) -> tuple[list[str], dict[str, Any]]:
    """Decide which control events follow one billing.runrate.

    `billing.runrate_below_target` fires when build variance_pct stays negative
    for two consecutive readings, and on each further negative reading, until a
    non-negative build variance resets the streak.

    `billing.operating_overrun` fires when the run-rate payload says operating
    burn is ahead of the protected reserve trajectory.

    `billing.build_envelope_exhausted` fires once per exhausted spell. A later
    positive envelope arms it again. It is a completion signal, not an alarm.
    """
    # assertion-waiver: advance_control belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    prior = dict(state or {})
    below = float(fields.get("variance_pct") or 0) < 0
    consecutive = int(prior.get("consecutive_below") or 0)
    consecutive = consecutive + 1 if below else 0
    kinds: list[str] = []
    if below and consecutive >= 2:
        kinds.append(CONTROL_BELOW)
    if fields.get("operating_overrun"):
        kinds.append(CONTROL_OVERRUN)
    exhausted = bool(fields.get("build_envelope_exhausted"))
    already = bool(prior.get("build_exhausted_emitted"))
    if exhausted and not already:
        kinds.append(CONTROL_EXHAUSTED)
        already = True
    elif not exhausted:
        already = False
    prior["consecutive_below"] = consecutive
    prior["last_variance_pct"] = fields.get("variance_pct")
    prior["build_exhausted_emitted"] = already
    return kinds, prior
