#!/usr/bin/env python3
"""Ops-event backbone helpers (envelope, CYCLELOG, gate parse, families).

Blake's doctrine: everything that might be context for action exists as an
event. Gardeners/builders consume events — never clocks or dashboards.

Canonical Kafka topic: detroit.transit.ops.events
Product: data-products/build-events/
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Namespaced event types — single enum for the ops backbone.
EVENT_TYPES = frozenset(
    {
        # github.*
        "github.pr.opened",
        "github.pr.merged",
        "github.pr.closed",
        "github.gate.passed",
        "github.gate.failed",
        "github.revert.opened",
        "github.revert.merged",
        "github.main.went_red",
        "github.main.went_green",
        # Merge sweep (dispatcher). paused halts unattended merges; enabled arms native auto-merge.
        "github.merge.enabled",
        "github.merge.paused",
        # billing.* (three-layer manufactured stream — see BILLING_SOURCES.md)
        "billing.grokbuild.cycle_usage",
        "billing.grokbuild.usage_snapshot",
        "billing.confluent.spend_snapshot",
        "billing.budget.spent",
        "billing.budget.threshold_crossed",
        "billing.runrate",
        "billing.runrate_evaluated",
        "billing.runrate_below_target",
        "billing.operating_overrun",
        "billing.build_envelope_exhausted",
        # dataquality.*
        "dataquality.feed.checked",
        "dataquality.contract.validation_failed",
        "dataquality.topic.freshness_breached",
        "dataquality.billing_drift_detected",
        # agent.*
        "agent.cycle.started",
        "agent.cycle.completed",
        "agent.cycle.escalated",
        # Dispatcher decisions (actuator). launched / skipped (with reason) / escalated.
        "agent.dispatcher.launched",
        "agent.dispatcher.skipped",
        "agent.dispatcher.escalated",
        # infra.*
        "infra.terraform.planned",
        "infra.terraform.applied",
        "infra.key.created",
        "infra.key.deleted",
        "infra.key.orphan_detected",
    }
)

# BUDGET.md 80% line of ENVELOPE_USD = 400
BUDGET_ENVELOPE_USD = 400.0
BUDGET_THRESHOLD_PCT = 0.80
BUDGET_THRESHOLD_USD = BUDGET_ENVELOPE_USD * BUDGET_THRESHOLD_PCT  # 320

OPS_TOPIC = "detroit.transit.ops.events"

# Gardener family → waking event types (see GARDENING.md)
GARDENER_TRIGGERS: dict[str, frozenset[str]] = {
    "feed": frozenset(
        {
            "dataquality.feed.checked",
            "dataquality.topic.freshness_breached",
        }
    ),
    "budget": frozenset(
        {
            "billing.budget.threshold_crossed",
            "billing.budget.spent",
            "billing.confluent.spend_snapshot",
            "billing.grokbuild.cycle_usage",
            "billing.grokbuild.usage_snapshot",
            "billing.runrate",
            "billing.runrate_evaluated",
            "billing.runrate_below_target",
            "billing.operating_overrun",
            "billing.build_envelope_exhausted",
            "dataquality.billing_drift_detected",
        }
    ),
    "gate-fixer": frozenset(
        {
            "github.gate.failed",
            "github.main.went_red",
        }
    ),
    "infra": frozenset(
        {
            "infra.terraform.planned",
            "infra.terraform.applied",
            "infra.key.orphan_detected",
            "infra.key.created",
            "infra.key.deleted",
        }
    ),
    "contract": frozenset(
        {
            "dataquality.contract.validation_failed",
            "dataquality.billing_drift_detected",
        }
    ),
    "builder-next": frozenset(
        {
            "github.pr.merged",
            "agent.cycle.completed",
            "agent.cycle.started",
        }
    ),
    "escalation": frozenset(
        {
            "agent.cycle.escalated",
            "agent.dispatcher.escalated",
            "github.merge.paused",
            "billing.budget.threshold_crossed",
            "billing.runrate_below_target",
            "billing.operating_overrun",
        }
    ),
    "fleet": frozenset(
        {
            "billing.runrate_below_target",
            "billing.build_envelope_exhausted",
            "agent.cycle.completed",
            "billing.runrate",
        }
    ),
}

# Token cost classes (Grok Build / agent burn — NOT Confluent $400).
COST_CLASS_OPERATING = "operating"
COST_CLASS_BUILD = "build"
COST_CLASSES = frozenset({COST_CLASS_OPERATING, COST_CLASS_BUILD})

# Role → cost_class (canonical mapping; restated in STEERING.md).
ROLE_COST_CLASS: dict[str, str] = {
    # operating — always-on layer
    "gardener": COST_CLASS_OPERATING,
    "feed": COST_CLASS_OPERATING,
    "budget": COST_CLASS_OPERATING,
    "gate-fixer": COST_CLASS_OPERATING,
    "infra": COST_CLASS_OPERATING,
    "contract": COST_CLASS_OPERATING,
    "escalation": COST_CLASS_OPERATING,
    "fleet": COST_CLASS_OPERATING,  # fleet governor itself is operating
    "verifier": COST_CLASS_OPERATING,
    "audit": COST_CLASS_OPERATING,
    "ops-events": COST_CLASS_OPERATING,
    "reconciliation": COST_CLASS_OPERATING,
    "runrate-monitor": COST_CLASS_OPERATING,
    "submission": COST_CLASS_OPERATING,  # Sun verification wave + submission assembly
    # build — feature work
    "builder": COST_CLASS_BUILD,
    "builder-next": COST_CLASS_BUILD,
    "data-product": COST_CLASS_BUILD,
    "streaming-agent": COST_CLASS_BUILD,
    "ui": COST_CLASS_BUILD,
    "flink": COST_CLASS_BUILD,
}

# Operating reserve safety factor: measured_op_rate × hours_left × this.
# 1.5× justified in BUDGET.md (deadline verification surge + dashboard lag).
OPERATING_RESERVE_SAFETY_FACTOR = 1.5

# Run-rate constants (Grok Build / agent token reservoir — NOT Confluent $400).
# Deadline: Sun Dec 13, 2026 11:59 PM PST = 2026-12-14T07:59:59Z
DEADLINE_UTC = datetime(2026, 12, 14, 7, 59, 59, tzinfo=timezone.utc)
# Documented blended $/token for converting credit-grant USD → token estimate.
# Assumption stated in BUDGET.md Run Rate; amend via PR if rates change.
BLENDED_USD_PER_1K_TOKENS = 0.02  # $0.02 per 1k tokens (blended in/out estimate)
BLENDED_TOKENS_PER_USD = 1000.0 / BLENDED_USD_PER_1K_TOKENS  # 50_000 tokens / USD


def cost_class_for_role(role: str | None) -> str:
    """Map agent role to cost_class; unknown roles default to build (feature work)."""
    if not role:
        return COST_CLASS_BUILD
    key = role.strip().lower().replace(" ", "-")
    return ROLE_COST_CLASS.get(key, COST_CLASS_BUILD)

GATE_RESULT_RE = re.compile(
    r"^\s*[-|*]*\s*\**(?P<name>[A-Za-z0-9 ._/&+-]+?)\**\s*[|:]\s*\**(?P<result>PASS|FAIL|SKIP)\**",
    re.IGNORECASE | re.MULTILINE,
)

NEXT_BACKLOG_PATTERNS = (
    re.compile(
        r"(?im)^\s*(?:next\s+(?:backlog(?:\s+item)?|cycle)|backlog\s+next)\s*[:\-–—]\s*(.+)$"
    ),
    re.compile(r"(?im)^\s*next\s*[:\-–—]\s*(BACKLOG\b.+)$"),
    re.compile(r"(?is)<!--\s*cycle-next:\s*(.+?)\s*-->"),
)

REVERT_TITLE_RE = re.compile(r"(?i)^\s*Revert\b")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def family_of(event_type: str) -> str:
    """Return the top-level family (github, billing, …)."""
    return event_type.split(".", 1)[0]


def gardeners_for(event_type: str) -> list[str]:
    """Return gardener ids that wake on this event type."""
    return sorted(g for g, types in GARDENER_TRIGGERS.items() if event_type in types)


def make_event(
    event_type: str,
    *,
    repo: str,
    actor: str,
    pr_number: int | None = None,
    payload: dict[str, Any] | None = None,
    event_id: str | None = None,
    occurred_at: str | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"unknown event type: {event_type}")
    body = payload or {}
    event: dict[str, Any] = {
        "event_id": event_id or str(uuid.uuid4()),
        "type": event_type,
        "family": family_of(event_type),
        "occurred_at": occurred_at or utc_now_iso(),
        "repo": repo,
        "pr_number": pr_number,
        "actor": actor,
        "source": source or "ops-events",
        "topic": OPS_TOPIC,
        "payload": body,
    }
    return event


def is_revert_title(title: str | None) -> bool:
    if not title:
        return False
    return bool(REVERT_TITLE_RE.search(title))


def parse_gate_results(pr_body: str | None) -> dict[str, str]:
    """Extract PASS/FAIL/SKIP rows from a PR description (VERIFY.md style)."""
    if not pr_body:
        return {}
    results: dict[str, str] = {}
    for match in GATE_RESULT_RE.finditer(pr_body):
        name = re.sub(r"\s+", " ", match.group("name")).strip(" -*|")
        result = match.group("result").upper()
        if name.lower() in {"check", "job", "name", "---"}:
            continue
        if len(name) > 80:
            continue
        results[name] = result
    return results


def extract_next_backlog_item(pr_body: str | None) -> str | None:
    """Return a next BACKLOG item named in the PR body, if any."""
    if not pr_body:
        return None
    for pattern in NEXT_BACKLOG_PATTERNS:
        match = pattern.search(pr_body)
        if match:
            item = match.group(1).strip().strip("*").strip()
            item = re.sub(r"\s+", " ", item)
            if item:
                return item
    soft = re.search(
        r"(?is)next.{0,40}?(BACKLOG\s*#?\s*\d+[^\n|]*)",
        pr_body,
    )
    if soft:
        return re.sub(r"\s+", " ", soft.group(1)).strip()
    return None


def cyclelog_has_pr(cyclelog_text: str, pr_number: int) -> bool:
    """True if CYCLELOG already has a row mentioning this PR (idempotency)."""
    patterns = (
        rf"\|\s*#?{pr_number}\s*\|",
        rf"\|\s*PR\s*#?{pr_number}\s*\|",
        rf"\(#?{pr_number}\)",
        rf"PR\s+#?{pr_number}\b",
    )
    return any(re.search(p, cyclelog_text) for p in patterns)


def format_gate_results(results: dict[str, str]) -> str:
    if not results:
        return "see PR body"
    return "; ".join(f"{k}={v}" for k, v in results.items())


def build_cyclelog_row(
    *,
    pr_number: int,
    title: str,
    gate_results: dict[str, str],
    date: str | None = None,
) -> str:
    unit = title.strip().replace("|", "/")
    if len(unit) > 80:
        unit = unit[:77] + "..."
    gate = format_gate_results(gate_results)
    return f"| {date or today_utc()} | {unit} | #{pr_number} | {gate} |"


def append_cyclelog_entry(cyclelog_path: Path, row: str, pr_number: int) -> bool:
    """Append a CYCLELOG row if this PR is not already present. Returns True if written."""
    text = cyclelog_path.read_text(encoding="utf-8") if cyclelog_path.exists() else ""
    if cyclelog_has_pr(text, pr_number):
        return False
    if not text.endswith("\n"):
        text += "\n"
    if "| date |" not in text.lower():
        text = (
            "# CYCLELOG\n\n"
            "One line per completed cycle after merge: `date | unit | PR | gate result`\n\n"
            "| date | unit | PR | gate result |\n"
            "| --- | --- | --- | --- |\n"
        )
    text += row.rstrip("\n") + "\n"
    cyclelog_path.write_text(text, encoding="utf-8")
    return True


def event_json_line(event: dict[str, Any]) -> str:
    return json.dumps(event, separators=(",", ":"), ensure_ascii=False)


def append_event_jsonl(path: Path, event: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(event_json_line(event))
        fh.write("\n")


def budget_threshold_crossed(*, burned_usd: float, remaining_usd: float | None = None) -> bool:
    """True when cumulative burn meets/exceeds BUDGET.md 80% line ($320)."""
    return float(burned_usd) >= BUDGET_THRESHOLD_USD


def parse_budget_ledger_remaining(budget_md: str) -> float | None:
    """Best-effort parse of the last ledger remaining cell in BUDGET.md."""
    rows = re.findall(
        r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|.*\|\s*([-+]?\d+(?:\.\d+)?)\s*\|?\s*$",
        budget_md,
        flags=re.MULTILINE,
    )
    if not rows:
        return None
    try:
        return float(rows[-1])
    except ValueError:
        return None


def escalation_issue_title(pr_number: int) -> str:
    return f"agent.cycle.escalated: PR #{pr_number} failed verify-gate twice"


def escalation_issue_body(
    *,
    pr_number: int,
    pr_url: str,
    title: str,
    failing_checks: list[str],
    run_url: str | None = None,
) -> str:
    checks = "\n".join(f"- `{c}`" for c in failing_checks) or "- (see workflow run)"
    run_line = f"\n- Workflow run: {run_url}" if run_url else ""
    return (
        f"## Escalation (`agent.cycle.escalated`)\n\n"
        f"The same PR failed the verification gate **twice**. "
        f"Per [CYCLES.md](../blob/main/CYCLES.md), stop cycling and escalate.\n\n"
        f"### Evidence\n\n"
        f"- PR: [{title}]({pr_url}) (#{pr_number})\n"
        f"- Failing checks:\n{checks}"
        f"{run_line}\n\n"
        f"Assignee: exception queue (@BlakeItOut).\n"
    )


def avro_symbol(event_type: str) -> str:
    """Map dotted event type to Avro enum symbol (dots → underscores)."""
    return event_type.replace(".", "_")


def hours_to_deadline(now: datetime | None = None) -> float:
    """Hours remaining until Sun Dec 13, 2026 11:59 PM PST. Floor at 0."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    secs = (DEADLINE_UTC - now).total_seconds()
    return max(0.0, secs / 3600.0)


def midnight_pt_utc(now: datetime | None = None) -> datetime:
    """Return today's America/Los_Angeles midnight as aware UTC datetime.

    Uses a fixed PST/PDT offset table for Dec 2026 (PST, UTC-8) so we need no
    zoneinfo dependency in GitHub Actions stdlib-only paths. Contest deadline
    window is PST.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    # December 2026 is standard time (PST = UTC-8).
    pt_offset = timedelta(hours=-8)
    local = now.astimezone(timezone(pt_offset))
    local_midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return local_midnight.astimezone(timezone.utc)


def credit_usd_to_tokens(usd: float) -> float:
    return float(usd) * BLENDED_TOKENS_PER_USD


def _event_cost_class(ev: dict[str, Any]) -> str:
    payload = ev.get("payload") or {}
    raw = payload.get("cost_class")
    if raw in COST_CLASSES:
        return str(raw)
    role = payload.get("role")
    return cost_class_for_role(str(role) if role else None)


def _class_rates(
    layer1: list[dict[str, Any]],
    *,
    cost_class: str,
    one_hour_ago: datetime,
    since_midnight: datetime,
    now: datetime,
    hours_since_midnight: float,
) -> dict[str, float]:
    def _occurred(ev: dict[str, Any]) -> datetime | None:
        raw = ev.get("occurred_at")
        if not raw:
            return None
        try:
            return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            return None

    def _tokens(ev: dict[str, Any]) -> float:
        payload = ev.get("payload") or {}
        return float(payload.get("tokens_in") or 0) + float(payload.get("tokens_out") or 0)

    def _usd(ev: dict[str, Any]) -> float:
        payload = ev.get("payload") or {}
        return float(payload.get("est_cost_usd") or 0)

    scoped = [e for e in layer1 if _event_cost_class(e) == cost_class]
    tok_1h = sum(_tokens(e) for e in scoped if (_occurred(e) or now) >= one_hour_ago)
    tok_mid = sum(_tokens(e) for e in scoped if (_occurred(e) or now) >= since_midnight)
    usd_1h = sum(_usd(e) for e in scoped if (_occurred(e) or now) >= one_hour_ago)
    return {
        "tokens_per_hour_rolling_1h": tok_1h,
        "tokens_per_hour_since_midnight_pt": tok_mid / hours_since_midnight,
        "usd_per_hour": usd_1h,
    }


def compute_runrate(
    *,
    events: list[dict[str, Any]],
    included_allowance_tokens_remaining: float | None = None,
    credit_grant_balance_usd: float | None = None,
    included_usage_pct: float | None = None,
    included_allowance_tokens_total: float | None = None,
    now: datetime | None = None,
    operating_safety_factor: float = OPERATING_RESERVE_SAFETY_FACTOR,
) -> dict[str, Any]:
    """Compute token-first run-rate with operating/build split + two envelopes.

    Total reservoir = included remaining + credit-grant×blended rate.
    operating_reserve = op_rate × hours_left × safety_factor (protected).
    build_envelope = max(0, reservoir − operating_reserve) — fleet target.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    layer1 = [e for e in events if e.get("type") == "billing.grokbuild.cycle_usage"]
    one_hour_ago = now - timedelta(hours=1)
    since_midnight = midnight_pt_utc(now)
    hours_since_midnight = max((now - since_midnight).total_seconds() / 3600.0, 1e-9)

    op = _class_rates(
        layer1,
        cost_class=COST_CLASS_OPERATING,
        one_hour_ago=one_hour_ago,
        since_midnight=since_midnight,
        now=now,
        hours_since_midnight=hours_since_midnight,
    )
    build = _class_rates(
        layer1,
        cost_class=COST_CLASS_BUILD,
        one_hour_ago=one_hour_ago,
        since_midnight=since_midnight,
        now=now,
        hours_since_midnight=hours_since_midnight,
    )
    combined_1h = op["tokens_per_hour_rolling_1h"] + build["tokens_per_hour_rolling_1h"]
    combined_mid = op["tokens_per_hour_since_midnight_pt"] + build["tokens_per_hour_since_midnight_pt"]
    combined_usd = op["usd_per_hour"] + build["usd_per_hour"]

    included_remaining = included_allowance_tokens_remaining
    if included_remaining is None and included_usage_pct is not None and included_allowance_tokens_total:
        included_remaining = max(
            0.0,
            float(included_allowance_tokens_total) * (1.0 - float(included_usage_pct) / 100.0),
        )
    if included_remaining is None:
        included_remaining = 0.0

    credit_tokens = credit_usd_to_tokens(credit_grant_balance_usd or 0.0)
    reservoir = float(included_remaining) + credit_tokens
    hours_left = hours_to_deadline(now)
    # Avoid cold-start false alarms when no Layer 2 / explicit reservoir inputs exist.
    reservoir_known = (
        included_allowance_tokens_remaining is not None
        or credit_grant_balance_usd is not None
        or (
            included_usage_pct is not None
            and included_allowance_tokens_total is not None
        )
    )

    # Prefer rolling 1h operating rate; fall back to since-midnight if cold start.
    op_rate = (
        op["tokens_per_hour_rolling_1h"]
        if op["tokens_per_hour_rolling_1h"] > 0
        else op["tokens_per_hour_since_midnight_pt"]
    )
    if hours_left <= 0:
        operating_reserve = 0.0
        build_envelope = reservoir
    else:
        operating_reserve = min(reservoir, op_rate * hours_left * float(operating_safety_factor))
        build_envelope = max(0.0, reservoir - operating_reserve)

    def _variance(actual: float, required: float) -> float:
        if required <= 0:
            return 0.0 if actual <= 0 else 1.0
        return (actual - required) / required

    build_required = (build_envelope / hours_left) if hours_left > 0 else 0.0
    build_actual = (
        build["tokens_per_hour_rolling_1h"]
        if build["tokens_per_hour_rolling_1h"] > 0
        else build["tokens_per_hour_since_midnight_pt"]
    )
    # Top-level variance_pct stays the BUILD fleet signal (BILLING_SOURCES / dispatcher).
    variance_pct = _variance(build_actual, build_required) if hours_left > 0 else 0.0

    op_allowed = (operating_reserve / hours_left) if hours_left > 0 else 0.0
    # Required operating rate spends the protected reserve by the deadline.
    op_required = op_allowed
    combined_actual = combined_1h if combined_1h > 0 else combined_mid
    combined_required = (reservoir / hours_left) if hours_left > 0 else 0.0
    if reservoir_known and hours_left > 0:
        op_variance = _variance(op_rate, op_required)
        combined_variance = _variance(combined_actual, combined_required)
    else:
        op_variance = 0.0
        combined_variance = 0.0
    operating_overrun = bool(
        reservoir_known and hours_left > 0 and operating_reserve > 0 and op_rate > op_allowed
    )
    build_exhausted = bool(reservoir_known and build_envelope <= 0)

    return {
        # Combined totals at the top level. variance_pct / required_tokens_per_hour are BUILD.
        "tokens_per_hour_rolling_1h": round(combined_1h, 4),
        "tokens_per_hour_since_midnight_pt": round(combined_mid, 4),
        "usd_per_hour": round(combined_usd, 6),
        "reservoir_remaining_tokens_est": round(reservoir, 2),
        "hours_to_deadline": round(hours_left, 4),
        "required_tokens_per_hour": round(build_required, 4),
        "variance_pct": round(variance_pct, 6),
        "variance_scope": "build",
        "operating": {
            "tokens_per_hour_rolling_1h": round(op["tokens_per_hour_rolling_1h"], 4),
            "tokens_per_hour_since_midnight_pt": round(op["tokens_per_hour_since_midnight_pt"], 4),
            "actual_tokens_per_hour": round(op_rate, 4),
            "usd_per_hour": round(op["usd_per_hour"], 6),
            "reservoir_remaining_tokens_est": round(operating_reserve, 2),
            "allowed_tokens_per_hour": round(op_allowed, 4),
            "required_tokens_per_hour": round(op_required, 4),
            "variance_pct": round(op_variance, 6),
        },
        "build": {
            "tokens_per_hour_rolling_1h": round(build["tokens_per_hour_rolling_1h"], 4),
            "tokens_per_hour_since_midnight_pt": round(build["tokens_per_hour_since_midnight_pt"], 4),
            "actual_tokens_per_hour": round(build_actual, 4),
            "usd_per_hour": round(build["usd_per_hour"], 6),
            "reservoir_remaining_tokens_est": round(build_envelope, 2),
            "required_tokens_per_hour": round(build_required, 4),
            "variance_pct": round(variance_pct, 6),
        },
        "combined": {
            "tokens_per_hour_rolling_1h": round(combined_1h, 4),
            "tokens_per_hour_since_midnight_pt": round(combined_mid, 4),
            "actual_tokens_per_hour": round(combined_actual, 4),
            "usd_per_hour": round(combined_usd, 6),
            "reservoir_remaining_tokens_est": round(reservoir, 2),
            "required_tokens_per_hour": round(combined_required, 4),
            "variance_pct": round(combined_variance, 6),
        },
        "operating_reserve_tokens": round(operating_reserve, 2),
        "build_envelope_tokens": round(build_envelope, 2),
        "operating_reserve_safety_factor": float(operating_safety_factor),
        "operating_overrun": operating_overrun,
        "build_envelope_exhausted": build_exhausted,
        "reservoir_known": reservoir_known,
        "blended_usd_per_1k_tokens": BLENDED_USD_PER_1K_TOKENS,
        "blended_tokens_per_usd": BLENDED_TOKENS_PER_USD,
        "deadline": "2026-12-13T23:59:59-08:00",
        "sourcing": "derived",
        "layer": 1,
        "delivery": "push",
        "staleness_note": "runrate recomputed on Layer1/Layer2 events only — not a heartbeat",
    }


def load_events_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out
