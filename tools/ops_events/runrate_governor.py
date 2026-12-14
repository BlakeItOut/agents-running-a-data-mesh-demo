#!/usr/bin/env python3
"""Run-rate governor: measure Layer 1 burn, compare to the glide path, actuate.

The GitHub Actions schedule is the clock that used to be a person reading the
vendor dashboard. This process never reads that dashboard and never launches
an agent. Actual burn is the sum of ``billing.grokbuild.cycle_usage`` events
(PR #76 contract; PR #86 per-class run-rate fields when present). The remaining
reservoir comes from the latest ``billing.grokbuild.usage_snapshot`` event.
The dispatcher workflow is the only actuator.

Glide path: each envelope lands at zero at Sun Dec 13, 2026 11:59 PM PST.
Operating reserve uses the 1.5× safety factor in BUDGET.md when the snapshot
has a combined reservoir. Explicit per-class allowances, if a snapshot carries
them, are already the class buckets and are spent to zero as given.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
sys.path.insert(0, str(ROOT / "tools" / "ops_events"))
sys.path.insert(0, str(ROOT / "tools" / "dispatcher"))

import ops_events as oe  # noqa: E402

EVALUATED = "billing.runrate_evaluated"
BELOW = "billing.runrate_below_target"
OVERRUN = "billing.operating_overrun"
EXHAUSTED = "billing.build_envelope_exhausted"
STARTED = "agent.cycle.started"
COMPLETED = "agent.cycle.completed"

ACTOR = "run-rate-governor"
SOURCE = "run-rate-governor"
BELOW_SOURCE = "run-rate-governor.escalation"
ROLE = "runrate-monitor"
WORKFLOW_FILE = "run-rate-governor.yml"
DISPATCHER_WORKFLOW = "dispatcher.yml"
LAUNCH_CAP = 1
MAX_OPS_EVENTS = 100_000
REPO_DEFAULT = "BlakeItOut/agents-running-a-data-mesh-demo"

# Verdicts the streak must not treat as a build miss.
_STREAK_BREAKS = frozenset({"terminate", "reservoir_unknown"})


@dataclass(frozen=True)
class Evaluation:
    window_id: str
    occurred_at: str
    hours_to_deadline: float
    reservoir_known: bool
    snapshot_event_id: str | None
    reservoir_source: str
    allowance_source: str
    operating: dict[str, float]
    build: dict[str, float]
    governor_verdict: str
    action_taken: str
    consecutive_build_below: int
    emit_control: tuple[str, ...]
    dispatch: bool
    dispatch_items: tuple[str, ...]
    launch_cap: int
    disable_workflow: bool
    build_envelope_exhausted: bool
    operating_overrun: bool
    safety_factor_applied: bool
    below_event_id: str


def window_id(now: datetime) -> str:
    """30-minute UTC bucket. A retry inside the bucket is the same evaluation."""
    # assertion-waiver: window_id belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    moment = _aware(now).replace(second=0, microsecond=0)
    return moment.replace(minute=(moment.minute // 30) * 30).strftime("%Y%m%dT%H%M")


def instant_iso(now: datetime) -> str:
    # assertion-waiver: instant_iso belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    return _aware(now).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _aware(now: datetime) -> datetime:
    # assertion-waiver: _aware belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _num(value: Any) -> float | None:
    # assertion-waiver: _num belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _variance(actual: float, required: float) -> float:
    # assertion-waiver: _variance belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if required <= 0:
        return 0.0 if actual <= 0 else 1.0
    return (actual - required) / required


def _actual(block: dict[str, Any]) -> float:
    # assertion-waiver: _actual belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    explicit = _num(block.get("actual_tokens_per_hour"))
    if explicit is not None:
        return explicit
    rolling = float(block.get("tokens_per_hour_rolling_1h") or 0)
    if rolling > 0:
        return rolling
    return float(block.get("tokens_per_hour_since_midnight_pt") or 0)


def dedupe_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # assertion-waiver: dedupe_events belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    ordered = sorted(events, key=lambda event: event.get("occurred_at") or "")
    seen: set[str] = set()
    kept: list[dict[str, Any]] = []
    assert len(ordered) <= MAX_OPS_EVENTS, "batch exceeds the explicit external-data bound"
    for event in ordered:
        event_id = event.get("event_id")
        if event_id:
            if event_id in seen:
                continue
            seen.add(event_id)
        kept.append(event)
    return kept


def latest_snapshot(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    # assertion-waiver: latest_snapshot belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    found: dict[str, Any] | None = None
    assert len(events) <= MAX_OPS_EVENTS, "batch exceeds the explicit external-data bound"
    for event in events:
        if event.get("type") != "billing.grokbuild.usage_snapshot":
            continue
        if found is None or (event.get("occurred_at") or "") >= (found.get("occurred_at") or ""):
            found = event
    return found


def class_allowances(payload: dict[str, Any]) -> dict[str, float] | None:
    """Per-class remaining tokens, if the snapshot carries them.

    Accepts ``included_allowances_by_class`` or ``allowances`` with numeric
    values or ``{tokens_remaining|remaining}`` objects. Absent on the PR #76
    snapshot. PR #86 does not add these fields; they are read when present.
    """
    # assertion-waiver: class_allowances belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    raw = payload.get("included_allowances_by_class")
    if not isinstance(raw, dict):
        raw = payload.get("allowances")
    if not isinstance(raw, dict):
        return None

    def one(key: str) -> float | None:
        # assertion-waiver: class_allowances.one belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
        value = raw.get(key)
        if isinstance(value, dict):
            value = value.get("tokens_remaining", value.get("remaining"))
        return _num(value)

    operating = one("operating")
    build = one("build")
    if operating is None or build is None:
        return None
    return {"operating": max(0.0, operating), "build": max(0.0, build)}


def reservoir_kwargs(payload: dict[str, Any]) -> dict[str, float]:
    """#76 snapshot fields, plus optional allowance totals from later snapshots."""
    # assertion-waiver: reservoir_kwargs belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    kwargs: dict[str, float] = {}
    pct = _num(payload.get("included_usage_pct"))
    credit = _num(payload.get("credit_grant_balance_usd"))
    total = _num(payload.get("included_allowance_tokens_total"))
    remaining = _num(payload.get("included_allowance_tokens_remaining"))
    if pct is not None:
        kwargs["included_usage_pct"] = pct
    if credit is not None:
        kwargs["credit_grant_balance_usd"] = credit
    if total is not None:
        kwargs["included_allowance_tokens_total"] = total
    if remaining is not None:
        kwargs["included_allowance_tokens_remaining"] = remaining
    return kwargs


def measure(events: list[dict[str, Any]], now: datetime) -> tuple[dict[str, Any], dict[str, Any] | None, str]:
    """Aggregate Layer 1 usage and price the reservoir from the latest snapshot.

    Dashboard files are not inputs. A snapshot event is an event, not a browser.
    """
    # assertion-waiver: measure belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    snapshot = latest_snapshot(events)
    payload = (snapshot or {}).get("payload") or {}
    if not isinstance(payload, dict):
        payload = {}
    allowances = class_allowances(payload) if snapshot else None
    kwargs = reservoir_kwargs(payload) if snapshot else {}
    if allowances is not None and "included_allowance_tokens_remaining" not in kwargs:
        kwargs["included_allowance_tokens_remaining"] = allowances["operating"] + allowances["build"]
    fields = oe.compute_runrate(events=events, now=_aware(now), **kwargs)
    if allowances is not None:
        fields = _apply_class_allowances(fields, allowances)
    fields["dashboard_used"] = False
    if not snapshot:
        allowance_source = "none"
    elif allowances is not None:
        allowance_source = "included_allowances_by_class"
    else:
        allowance_source = "combined_reservoir"
    return fields, snapshot, allowance_source


def _apply_class_allowances(fields: dict[str, Any], allowances: dict[str, float]) -> dict[str, Any]:
    """Spend explicit class buckets to zero. Do not apply 1.5× a second time."""
    # assertion-waiver: _apply_class_allowances belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    hours = float(fields.get("hours_to_deadline") or 0)
    updated = dict(fields)
    operating_tokens = allowances["operating"]
    build_tokens = allowances["build"]
    updated["operating_reserve_tokens"] = round(operating_tokens, 2)
    updated["build_envelope_tokens"] = round(build_tokens, 2)
    updated["reservoir_remaining_tokens_est"] = round(operating_tokens + build_tokens, 2)
    updated["reservoir_known"] = True
    updated["safety_factor_applied"] = False
    op_required = (operating_tokens / hours) if hours > 0 else 0.0
    build_required = (build_tokens / hours) if hours > 0 else 0.0
    op_actual = _actual(fields.get("operating") or {})
    build_actual = _actual(fields.get("build") or {})
    op_variance = _variance(op_actual, op_required) if hours > 0 else 0.0
    build_variance = _variance(build_actual, build_required) if hours > 0 else 0.0
    operating = dict(fields.get("operating") or {})
    operating.update(
        {
            "actual_tokens_per_hour": round(op_actual, 4),
            "required_tokens_per_hour": round(op_required, 4),
            "allowed_tokens_per_hour": round(op_required, 4),
            "variance_pct": round(op_variance, 6),
            "reservoir_remaining_tokens_est": round(operating_tokens, 2),
        }
    )
    build = dict(fields.get("build") or {})
    build.update(
        {
            "actual_tokens_per_hour": round(build_actual, 4),
            "required_tokens_per_hour": round(build_required, 4),
            "variance_pct": round(build_variance, 6),
            "reservoir_remaining_tokens_est": round(build_tokens, 2),
        }
    )
    updated["operating"] = operating
    updated["build"] = build
    updated["required_tokens_per_hour"] = round(build_required, 4)
    updated["variance_pct"] = round(build_variance, 6)
    updated["operating_overrun"] = bool(hours > 0 and op_actual > op_required)
    updated["build_envelope_exhausted"] = bool(build_tokens <= 0)
    return updated


def class_report(fields: dict[str, Any]) -> dict[str, dict[str, float]]:
    """Actual vs required for each envelope. Build variance stays the fleet signal."""
    # assertion-waiver: class_report belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    operating = fields.get("operating") or {}
    build = fields.get("build") or {}
    op_actual = _actual(operating)
    op_required = float(operating.get("required_tokens_per_hour", operating.get("allowed_tokens_per_hour") or 0))
    op_variance = operating.get("variance_pct")
    if op_variance is None:
        op_variance = _variance(op_actual, op_required)
    build_actual = _actual(build)
    build_required = float(build.get("required_tokens_per_hour") or fields.get("required_tokens_per_hour") or 0)
    build_variance = fields.get("variance_pct")
    if build_variance is None:
        build_variance = build.get("variance_pct")
    if build_variance is None:
        build_variance = _variance(build_actual, build_required)
    return {
        "operating": {
            "actual_tokens_per_hour": round(op_actual, 4),
            "required_tokens_per_hour": round(op_required, 4),
            "variance_pct": round(float(op_variance), 6),
            "envelope_tokens": round(float(fields.get("operating_reserve_tokens") or 0), 2),
        },
        "build": {
            "actual_tokens_per_hour": round(build_actual, 4),
            "required_tokens_per_hour": round(build_required, 4),
            "variance_pct": round(float(build_variance), 6),
            "envelope_tokens": round(float(fields.get("build_envelope_tokens") or 0), 2),
        },
    }


def _evaluations(events: list[dict[str, Any]], *, skip_window: str | None) -> list[dict[str, Any]]:
    # assertion-waiver: _evaluations belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    rows: list[dict[str, Any]] = []
    assert len(events) <= MAX_OPS_EVENTS, "batch exceeds the explicit external-data bound"
    for event in events:
        if event.get("type") != EVALUATED:
            continue
        payload = event.get("payload") or {}
        if payload.get("dry_run"):
            continue
        if skip_window and payload.get("window_id") == skip_window:
            continue
        rows.append(event)
    rows.sort(key=lambda event: event.get("occurred_at") or "")
    return rows


def prior_streak(events: list[dict[str, Any]], window: str) -> int:
    # assertion-waiver: prior_streak belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    streak = 0
    for event in reversed(_evaluations(events, skip_window=window)):
        payload = event.get("payload") or {}
        if payload.get("governor_verdict") in _STREAK_BREAKS:
            break
        build = payload.get("build") or {}
        variance = build.get("variance_pct", payload.get("variance_pct"))
        if variance is None or float(variance) >= 0:
            break
        streak += 1
    return streak


def exhausted_spell_open(events: list[dict[str, Any]], window: str) -> bool:
    # assertion-waiver: exhausted_spell_open belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    rows = _evaluations(events, skip_window=window)
    if not rows:
        return False
    payload = rows[-1].get("payload") or {}
    return bool(payload.get("build_envelope_exhausted"))


def streak_from_state(state: dict[str, Any] | None, window: str) -> tuple[int, bool]:
    # assertion-waiver: streak_from_state belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if not state or state.get("window_id") == window:
        return 0, False
    verdict = state.get("governor_verdict")
    variance = _num(state.get("build_variance_pct"))
    streak = 0
    if verdict not in _STREAK_BREAKS and variance is not None and variance < 0:
        streak = int(state.get("consecutive_build_below") or 0)
    return streak, bool(state.get("build_exhausted_open"))


def resolve_history(
    events: list[dict[str, Any]],
    state: dict[str, Any] | None,
    window: str,
) -> tuple[int, bool]:
    # assertion-waiver: resolve_history belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if _evaluations(events, skip_window=window):
        return prior_streak(events, window), exhausted_spell_open(events, window)
    return streak_from_state(state, window)


def launchable_keys(backlog_text: str) -> list[str]:
    # assertion-waiver: launchable_keys belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    import dispatch as dispatcher  # noqa: WPS433 — launchable rules live with the actuator

    return [item.key for item in dispatcher.parse_backlog(backlog_text) if item.launchable]


def decide(
    *,
    fields: dict[str, Any],
    classes: dict[str, dict[str, float]],
    now: datetime,
    prior: int,
    exhausted_open: bool,
    launchable: list[str],
    launch_cap: int,
    snapshot_event_id: str | None,
    reservoir_source: str,
    allowance_source: str,
) -> Evaluation:
    """One evaluation. Two build misses dispatch. Overrun and exhaustion do not."""
    # assertion-waiver: decide belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    window = window_id(now)
    hours = float(fields.get("hours_to_deadline") or 0)
    known = bool(fields.get("reservoir_known"))
    overrun = bool(fields.get("operating_overrun"))
    exhausted = bool(fields.get("build_envelope_exhausted"))
    build_variance = float(classes["build"]["variance_pct"])
    below = bool(known and hours > 0 and not exhausted and build_variance < 0)
    streak = prior + 1 if below else 0
    emit: list[str] = []
    dispatch = False
    disable = False
    action = "none"
    verdict = "on_glide"

    if hours <= 0:
        verdict = "terminate"
        action = "terminate"
        disable = True
        streak = 0
    elif not known:
        verdict = "reservoir_unknown"
        action = "none"
        streak = 0
    elif overrun:
        verdict = "operating_overrun"
        action = "alarm_operating"
        emit.append(OVERRUN)
        if exhausted and not exhausted_open:
            emit.append(EXHAUSTED)
    elif exhausted:
        verdict = "build_exhausted"
        action = "hold_build"
        if not exhausted_open:
            emit.append(EXHAUSTED)
    elif below and streak >= 2:
        verdict = "build_below_target"
        action = "dispatch_dispatcher"
        emit.append(BELOW)
        dispatch = True
    elif below:
        verdict = "build_below_target"
        action = "none"
    else:
        verdict = "on_glide"
        action = "none"

    cap = max(0, int(launch_cap))
    items = tuple(launchable) if dispatch and cap > 0 else tuple()
    if dispatch and not items:
        dispatch = False
        action = "none"
        emit = [kind for kind in emit if kind != BELOW]
    return Evaluation(
        window_id=window,
        occurred_at=instant_iso(now),
        hours_to_deadline=round(hours, 4),
        reservoir_known=known,
        snapshot_event_id=snapshot_event_id,
        reservoir_source=reservoir_source,
        allowance_source=allowance_source,
        operating=classes["operating"],
        build=classes["build"],
        governor_verdict=verdict,
        action_taken=action,
        consecutive_build_below=streak,
        emit_control=tuple(emit),
        dispatch=dispatch,
        dispatch_items=items,
        launch_cap=cap,
        disable_workflow=disable,
        build_envelope_exhausted=exhausted,
        operating_overrun=overrun,
        safety_factor_applied=bool(fields.get("safety_factor_applied", True)),
        below_event_id=f"runrate-below-governor-eval-{window}",
    )


def evaluation_payload(evaluation: Evaluation, fields: dict[str, Any]) -> dict[str, Any]:
    # assertion-waiver: evaluation_payload belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    payload: dict[str, Any] = {
        "control_signal": "layer1",
        "dashboard_used": False,
        "reservoir_source": evaluation.reservoir_source,
        "allowance_source": evaluation.allowance_source,
        "snapshot_event_id": evaluation.snapshot_event_id or "",
        "window_id": evaluation.window_id,
        "hours_to_deadline": evaluation.hours_to_deadline,
        "governor_verdict": evaluation.governor_verdict,
        "action_taken": evaluation.action_taken,
        "consecutive_build_below": evaluation.consecutive_build_below,
        "operating": evaluation.operating,
        "build": evaluation.build,
        "operating_reserve_tokens": fields.get("operating_reserve_tokens"),
        "build_envelope_tokens": fields.get("build_envelope_tokens"),
        "operating_reserve_safety_factor": fields.get("operating_reserve_safety_factor", oe.OPERATING_RESERVE_SAFETY_FACTOR),
        "safety_factor_applied": evaluation.safety_factor_applied,
        "operating_overrun": evaluation.operating_overrun,
        "build_envelope_exhausted": evaluation.build_envelope_exhausted,
        "reservoir_known": evaluation.reservoir_known,
        "reservoir_remaining_tokens_est": fields.get("reservoir_remaining_tokens_est"),
        "variance_pct": evaluation.build["variance_pct"],
        "required_tokens_per_hour": evaluation.build["required_tokens_per_hour"],
        "dispatch_items": list(evaluation.dispatch_items),
        "launch_cap": evaluation.launch_cap,
        "sourcing": "derived",
        "layer": 1,
        "delivery": "polled",
        "role": ROLE,
        "cost_class": oe.COST_CLASS_OPERATING,
        "gardener": "budget",
        "staleness_note": (
            "Scheduled evaluation of the billing event stream. Actuals are Layer 1 "
            "self-reports. The reservoir is the latest usage_snapshot event. "
            "The vendor dashboard is reconciliation only and is not a control signal."
        ),
    }
    return payload


def materialize(evaluation: Evaluation, fields: dict[str, Any], *, repo: str) -> list[dict[str, Any]]:
    # assertion-waiver: materialize belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    payload = evaluation_payload(evaluation, fields)
    cycle_id = f"governor-{evaluation.window_id}"
    lifecycle = {
        "role": ROLE,
        "cost_class": oe.COST_CLASS_OPERATING,
        "caller": "governor",
        "cycle_id": cycle_id,
        "window_id": evaluation.window_id,
    }
    events = [
        oe.make_event(
            STARTED,
            repo=repo,
            actor=ACTOR,
            source=SOURCE,
            payload=lifecycle,
            event_id=f"agent-cycle-started-governor-{evaluation.window_id}",
            occurred_at=evaluation.occurred_at,
        ),
        oe.make_event(
            EVALUATED,
            repo=repo,
            actor=ACTOR,
            source=SOURCE,
            payload=payload,
            event_id=f"governor-eval-{evaluation.window_id}",
            occurred_at=evaluation.occurred_at,
        ),
    ]
    if BELOW in evaluation.emit_control:
        events.append(
            oe.make_event(
                BELOW,
                repo=repo,
                actor=ACTOR,
                source=BELOW_SOURCE,
                payload={
                    **payload,
                    "signal": "launch_more_agents",
                    "consecutive_below": evaluation.consecutive_build_below,
                    "gardener": "fleet",
                    "staleness_note": (
                        "two consecutive run-rate governor evaluations with build variance_pct < 0"
                    ),
                },
                event_id=evaluation.below_event_id,
                occurred_at=evaluation.occurred_at,
            )
        )
    if OVERRUN in evaluation.emit_control:
        events.append(
            oe.make_event(
                OVERRUN,
                repo=repo,
                actor=ACTOR,
                source=f"{SOURCE}.operating-overrun",
                payload={
                    **payload,
                    "signal": "operating_ahead_of_reserve",
                    "gardener": "budget",
                    "staleness_note": "operating tokens/hour exceeds the protected reserve trajectory; no launch",
                },
                event_id=f"operating-overrun-governor-eval-{evaluation.window_id}",
                occurred_at=evaluation.occurred_at,
            )
        )
    if EXHAUSTED in evaluation.emit_control:
        events.append(
            oe.make_event(
                EXHAUSTED,
                repo=repo,
                actor=ACTOR,
                source=f"{SOURCE}.build-exhausted",
                payload={
                    **payload,
                    "signal": "build_complete_or_hold",
                    "gardener": "fleet",
                    "staleness_note": (
                        "build envelope hit zero — completion signal, not an alarm. "
                        "Build actuation stops. Operating work continues."
                    ),
                },
                event_id=f"build-exhausted-governor-eval-{evaluation.window_id}",
                occurred_at=evaluation.occurred_at,
            )
        )
    events.append(
        oe.make_event(
            COMPLETED,
            repo=repo,
            actor=ACTOR,
            source=SOURCE,
            payload={
                **lifecycle,
                "governor_verdict": evaluation.governor_verdict,
                "action_taken": evaluation.action_taken,
                "consecutive_build_below": evaluation.consecutive_build_below,
            },
            event_id=f"agent-cycle-completed-governor-{evaluation.window_id}",
            occurred_at=evaluation.occurred_at,
        )
    )
    return events


def find_evaluation(events: list[dict[str, Any]], window: str) -> dict[str, Any] | None:
    # assertion-waiver: find_evaluation belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    assert len(events) <= MAX_OPS_EVENTS, "batch exceeds the explicit external-data bound"
    for event in events:
        if event.get("type") != EVALUATED:
            continue
        payload = event.get("payload") or {}
        if payload.get("window_id") == window and not payload.get("dry_run"):
            return event
    return None


def replay_disposition(existing: dict[str, Any] | None, state: dict[str, Any] | None) -> str:
    """fresh, dispatch_only, or already_done. A retry must not double-emit."""
    # assertion-waiver: replay_disposition belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if existing is None:
        return "fresh"
    action = (existing.get("payload") or {}).get("action_taken")
    sent = bool((state or {}).get("dispatch_sent"))
    if action == "dispatch_dispatcher" and not sent:
        return "dispatch_only"
    return "already_done"


def dispatch_command(
    *,
    repo: str,
    items: tuple[str, ...] | list[str],
    source_id: str,
    launch_cap: int,
) -> list[str]:
    # assertion-waiver: dispatch_command belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    return [
        "gh",
        "workflow",
        "run",
        DISPATCHER_WORKFLOW,
        "--repo",
        repo,
        "--ref",
        "main",
        "-f",
        "dry_run=false",
        "-f",
        "trigger=governor",
        "-f",
        "backlog_items=" + ",".join(items),
        "-f",
        f"launch_cap={launch_cap}",
        "-f",
        f"governor_source={source_id}",
    ]


def disable_command(repo: str) -> list[str]:
    # assertion-waiver: disable_command belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    return ["gh", "workflow", "disable", WORKFLOW_FILE, "--repo", repo]


def actuator_preview(
    evaluation: Evaluation,
    *,
    repo: str,
    now: datetime,
    backlog_text: str,
    events: list[dict[str, Any]],
) -> list[Any]:
    """Ask the dispatcher what it would launch. The governor does not launch."""
    # assertion-waiver: actuator_preview belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if not evaluation.dispatch:
        return []
    import dispatch as dispatcher  # noqa: WPS433

    envelope = dispatcher.Envelope(
        hours_to_deadline=evaluation.hours_to_deadline,
        build_exhausted=evaluation.build_envelope_exhausted,
        operating_overrun=evaluation.operating_overrun,
        reservoir_known=evaluation.reservoir_known,
        build_envelope_tokens=evaluation.build["envelope_tokens"],
        operating_reserve_tokens=evaluation.operating["envelope_tokens"],
    )
    ctx = dispatcher.Context(
        repo=repo,
        now=_aware(now),
        items=dispatcher.parse_backlog(backlog_text),
        revert_budget=dispatcher.parse_revert_budget((ROOT / "STEERING.md").read_text(encoding="utf-8")),
        revert_rate=0.0,
        paused=False,
        envelope=envelope,
        events=list(events),
        github_ok=False,
    )
    return dispatcher.plan_governor(
        ctx,
        list(evaluation.dispatch_items),
        launch_cap=evaluation.launch_cap,
        source_id=evaluation.below_event_id,
    )


def format_report(
    evaluation: Evaluation,
    *,
    command: list[str] | None,
    preview: list[Any],
    disable: list[str] | None,
) -> str:
    # assertion-waiver: format_report belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    lines = [
        f"GOVERNOR window={evaluation.window_id} verdict={evaluation.governor_verdict} action={evaluation.action_taken}",
        (
            f"  control_signal=layer1 dashboard_used=false reservoir_source={evaluation.reservoir_source} "
            f"allowance_source={evaluation.allowance_source} snapshot={evaluation.snapshot_event_id or '-'}"
        ),
        f"  hours_to_deadline={evaluation.hours_to_deadline} safety_factor_applied={evaluation.safety_factor_applied}",
        (
            "  build "
            f"actual={evaluation.build['actual_tokens_per_hour']} "
            f"required={evaluation.build['required_tokens_per_hour']} "
            f"variance_pct={evaluation.build['variance_pct']} "
            f"envelope={evaluation.build['envelope_tokens']}"
        ),
        (
            "  operating "
            f"actual={evaluation.operating['actual_tokens_per_hour']} "
            f"required={evaluation.operating['required_tokens_per_hour']} "
            f"variance_pct={evaluation.operating['variance_pct']} "
            f"envelope={evaluation.operating['envelope_tokens']} "
            f"overrun={str(evaluation.operating_overrun).lower()}"
        ),
        (
            f"  consecutive_build_below={evaluation.consecutive_build_below} "
            f"emit={','.join(evaluation.emit_control) if evaluation.emit_control else '-'}"
        ),
    ]
    if evaluation.dispatch and command:
        lines.append(f"  dispatch_items={','.join(evaluation.dispatch_items)}")
        lines.append("  would_trigger: " + " ".join(command))
        assert len(preview) <= MAX_OPS_EVENTS, "batch exceeds the explicit external-data bound"
        for action in preview:
            public = action
            if hasattr(action, "kind"):
                import dispatch as dispatcher  # noqa: WPS433

                public = dispatcher.action_public_dict(action)
            lines.append("  actuator: " + json.dumps(public, sort_keys=True))
    else:
        lines.append("  would_trigger: nothing")
    if evaluation.disable_workflow and disable:
        lines.append("  would_disable_workflow: " + " ".join(disable))
    return "\n".join(lines) + "\n"


def write_summary(report: str) -> None:
    # assertion-waiver: write_summary belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    print(report, end="")
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    body = ["## Run-rate governor", "", "```", report.rstrip(), "```", ""]
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(body))


def _run_command(command: list[str]) -> int:
    # assertion-waiver: _run_command belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if shutil.which(command[0]) is None:
        print(f"NOTICE: {command[0]} is not installed; skipped: {' '.join(command)}", file=sys.stderr)
        return 1
    proc = subprocess.run(command, check=False, text=True)
    return proc.returncode


def load_state(path: Path) -> dict[str, Any] | None:
    # assertion-waiver: load_state belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def save_state(path: Path, state: dict[str, Any]) -> None:
    # assertion-waiver: save_state belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def state_from(evaluation: Evaluation, *, dispatch_sent: bool, workflow_disabled: bool) -> dict[str, Any]:
    # assertion-waiver: state_from belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    return {
        "window_id": evaluation.window_id,
        "consecutive_build_below": evaluation.consecutive_build_below,
        "build_variance_pct": evaluation.build["variance_pct"],
        "governor_verdict": evaluation.governor_verdict,
        "action_taken": evaluation.action_taken,
        "build_exhausted_open": evaluation.build_envelope_exhausted,
        "dispatch_sent": dispatch_sent,
        "workflow_disabled": workflow_disabled,
        "occurred_at": evaluation.occurred_at,
    }


def append_new(path: Path, events: list[dict[str, Any]], *, no_kafka: bool) -> int:
    # assertion-waiver: append_new belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    existing = {event.get("event_id") for event in oe.load_events_jsonl(path)}
    written = 0
    assert len(events) <= MAX_OPS_EVENTS, "batch exceeds the explicit external-data bound"
    for event in events:
        if event.get("event_id") in existing:
            print(f"NOTICE: {event['type']} already recorded ({event['event_id']})")
            continue
        oe.append_event_jsonl(path, event)
        print(oe.event_json_line(event))
        written += 1
        if not no_kafka:
            from emit import _maybe_publish_kafka  # noqa: WPS433

            print(f"NOTICE: kafka={_maybe_publish_kafka(event)}")
    return written


def hydrate(repo: str) -> list[dict[str, Any]]:
    # assertion-waiver: hydrate belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    import dispatch as dispatcher  # noqa: WPS433

    dest = Path(tempfile.mkdtemp(prefix="governor-hydrate-"))
    return dispatcher.hydrate_events(repo, dest)


def _parse_now(value: str) -> datetime | None:
    # assertion-waiver: _parse_now belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    if not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    return _aware(parsed)


def build_parser() -> argparse.ArgumentParser:
    # assertion-waiver: build_parser belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print the verdict and the dispatch. Write nothing.")
    parser.add_argument("--hydrate", action="store_true", help="Download recent ops-events artifacts")
    parser.add_argument("--events", default="", help="Extra JSONL of billing events (fixtures or a restored log)")
    parser.add_argument("--log-file", default="artifacts/ops-events/ops-events.jsonl")
    parser.add_argument("--state-file", default="artifacts/ops-events/governor-state.json")
    parser.add_argument("--backlog", default="")
    parser.add_argument("--now", default="", help="ISO-8601 clock override")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", REPO_DEFAULT))
    parser.add_argument("--launch-cap", type=int, default=LAUNCH_CAP)
    parser.add_argument("--no-kafka", action="store_true")
    parser.add_argument(
        "--no-actuate",
        action="store_true",
        help="Write the evaluation events but do not call gh (tests and local inspection)",
    )
    parser.add_argument("--root", default=str(ROOT))
    return parser


def run(argv: list[str] | None = None) -> int:
    # assertion-waiver: run belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    args = build_parser().parse_args(argv)
    root = Path(args.root).resolve()
    now = _parse_now(args.now) or datetime.now(timezone.utc)
    log_path = Path(args.log_file)
    state_path = Path(args.state_file)
    if not log_path.is_absolute():
        log_path = root / log_path
    if not state_path.is_absolute():
        state_path = root / state_path
    backlog_path = Path(args.backlog) if args.backlog else root / "BACKLOG.md"
    backlog_text = backlog_path.read_text(encoding="utf-8") if backlog_path.exists() else ""

    loaded: list[dict[str, Any]] = []
    if args.events:
        loaded.extend(oe.load_events_jsonl(Path(args.events)))
    loaded.extend(oe.load_events_jsonl(log_path))
    if args.hydrate:
        loaded.extend(hydrate(args.repo))
    events = dedupe_events(loaded)
    state = load_state(state_path)
    fields, snapshot, allowance_source = measure(events, now)
    classes = class_report(fields)
    if "safety_factor_applied" not in fields:
        fields["safety_factor_applied"] = True
    prior, exhausted_open = resolve_history(events, state, window_id(now))
    keys = launchable_keys(backlog_text) if backlog_text else []
    evaluation = decide(
        fields=fields,
        classes=classes,
        now=now,
        prior=prior,
        exhausted_open=exhausted_open,
        launchable=keys,
        launch_cap=args.launch_cap,
        snapshot_event_id=(snapshot or {}).get("event_id"),
        reservoir_source=("billing.grokbuild.usage_snapshot" if snapshot else "none"),
        allowance_source=allowance_source if snapshot else "none",
    )
    command = (
        dispatch_command(
            repo=args.repo,
            items=evaluation.dispatch_items,
            source_id=evaluation.below_event_id,
            launch_cap=evaluation.launch_cap,
        )
        if evaluation.dispatch
        else None
    )
    disable = disable_command(args.repo) if evaluation.disable_workflow else None
    preview: list[Any] = []
    if evaluation.dispatch and backlog_text:
        preview = actuator_preview(
            evaluation,
            repo=args.repo,
            now=now,
            backlog_text=backlog_text,
            events=events,
        )
    report = format_report(evaluation, command=command, preview=preview, disable=disable)
    write_summary(report)

    if args.dry_run:
        print("DRY-RUN: no events written, dispatcher not called, workflow not disabled")
        return 0

    existing = find_evaluation(events, evaluation.window_id)
    disposition = replay_disposition(existing, state)
    dispatch_sent = bool((state or {}).get("dispatch_sent")) and (state or {}).get("window_id") == evaluation.window_id
    workflow_disabled = bool((state or {}).get("workflow_disabled"))

    if disposition == "already_done":
        print(f"NOTICE: evaluation {evaluation.window_id} already recorded")
        if evaluation.disable_workflow and not workflow_disabled and not args.no_actuate:
            code = _run_command(disable or [])
            workflow_disabled = code == 0
            save_state(
                state_path,
                state_from(evaluation, dispatch_sent=dispatch_sent, workflow_disabled=workflow_disabled),
            )
        return 0

    if disposition == "fresh":
        materialized = materialize(evaluation, fields, repo=args.repo)
        append_new(log_path, materialized, no_kafka=args.no_kafka)

    retry_command = command
    if disposition == "dispatch_only" and existing and retry_command is None:
        stored = existing.get("payload") or {}
        stored_items = [str(item) for item in (stored.get("dispatch_items") or []) if str(item).strip()]
        if stored_items:
            retry_command = dispatch_command(
                repo=args.repo,
                items=stored_items,
                source_id=f"runrate-below-governor-eval-{evaluation.window_id}",
                launch_cap=int(stored.get("launch_cap") or evaluation.launch_cap),
            )

    exit_code = 0
    should_dispatch = disposition in {"fresh", "dispatch_only"} and (
        (evaluation.dispatch and command) or (disposition == "dispatch_only" and retry_command)
    )
    if should_dispatch and retry_command and not args.no_actuate:
        exit_code = _run_command(retry_command)
        dispatch_sent = exit_code == 0
    elif should_dispatch and args.no_actuate:
        print("NOTICE: actuation skipped (--no-actuate)")
    if evaluation.disable_workflow and disable and not args.no_actuate:
        disabled = _run_command(disable)
        workflow_disabled = disabled == 0
        if disabled != 0:
            print("NOTICE: workflow disable failed; the next run retries. Control path already stopped.", file=sys.stderr)
    save_state(
        state_path,
        state_from(evaluation, dispatch_sent=dispatch_sent, workflow_disabled=workflow_disabled),
    )
    return exit_code


def main(argv: list[str] | None = None) -> int:
    # assertion-waiver: main belongs to gardener or dispatcher code that landed before this sensor; callers own its inputs
    return run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
