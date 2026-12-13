#!/usr/bin/env python3
"""Build-event envelopes for revert metrics (event-stream, not a daily job).

Envelope shape matches the sibling build-events product
(`data-products/build-events/schemas/event-envelope.schema.json` on PR #46):
event_id, type, occurred_at, repo, pr_number, actor, payload.

Extended types owned by this revert system (sibling contract to add):
  - revert.opened
  - revert.merged

Known shared types we also emit:
  - pr.merged          (every merge; payload carries REVERTS.md ledger fields)
  - cycle.escalated    (revert-rate budget breach — immediate)
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Types we emit today. Sibling build-events enum should absorb revert.*.
EVENT_TYPES = frozenset(
    {
        "pr.merged",
        "revert.opened",
        "revert.merged",
        "cycle.escalated",
    }
)

DEFAULT_LOG = Path("artifacts/build-events/events.jsonl")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def make_event(
    event_type: str,
    *,
    repo: str,
    actor: str,
    pr_number: int | None = None,
    payload: dict[str, Any] | None = None,
    event_id: str | None = None,
    occurred_at: str | None = None,
) -> dict[str, Any]:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"unknown revert/build event type: {event_type}")
    return {
        "event_id": event_id or str(uuid.uuid4()),
        "type": event_type,
        "occurred_at": occurred_at or utc_now_iso(),
        "repo": repo,
        "pr_number": pr_number,
        "actor": actor,
        "payload": payload or {},
    }


def append_event(path: Path, event: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, separators=(",", ":"), ensure_ascii=False))
        fh.write("\n")


def load_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        out.append(json.loads(line))
    return out


def merge_ledger_payload(
    *,
    sha: str,
    subject: str,
    kind: str,
    is_revert_landing: bool = False,
    automated: bool = False,
    confidence: str | None = None,
    gate_run_url: str | None = None,
    reverted_sha: str | None = None,
    time_to_revert_sec: float | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fields REVERTS.md needs from each merge / revert event."""
    payload: dict[str, Any] = {
        "sha": sha,
        "subject": subject,
        "kind": kind,
        "is_revert_landing": is_revert_landing,
        "automated": automated,
    }
    if confidence is not None:
        payload["confidence"] = confidence
    if gate_run_url is not None:
        payload["evidence_url"] = gate_run_url
        payload["gate_run_url"] = gate_run_url
    if reverted_sha is not None:
        payload["reverted_sha"] = reverted_sha
    if time_to_revert_sec is not None:
        payload["time_to_revert_sec"] = time_to_revert_sec
    if extra:
        payload.update(extra)
    return payload
