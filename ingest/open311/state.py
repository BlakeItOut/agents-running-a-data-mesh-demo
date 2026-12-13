"""Persistent poller state: seen request IDs and last-seen timestamps."""

from __future__ import annotations

import json
import tempfile
from copy import copy
from pathlib import Path
from typing import Any


STATE_VERSION = 1


class PollerState:
    """Track which Open311 requests have already been emitted and at which update time."""

    def __init__(
        self,
        path: str | Path,
        *,
        agency_id: str = "507",
    ) -> None:
        self.path = Path(path)
        self.agency_id = agency_id
        self.last_seen_updated_at: str | None = None
        self.last_poll_at: str | None = None
        # service_request_id -> last emitted updated_datetime
        self.requests: dict[str, str] = {}
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> None:
        if not self.path.exists():
            return
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"invalid state file (expected object): {self.path}")
        self.agency_id = str(raw.get("agency_id", self.agency_id))
        self.last_seen_updated_at = raw.get("last_seen_updated_at")
        self.last_poll_at = raw.get("last_poll_at")
        requests = raw.get("requests") or {}
        if not isinstance(requests, dict):
            raise ValueError(f"invalid state.requests (expected object): {self.path}")
        self.requests = {str(k): str(v) for k, v in requests.items() if v is not None}

    def save(self) -> None:
        payload: dict[str, Any] = {
            "version": STATE_VERSION,
            "agency_id": self.agency_id,
            "last_seen_updated_at": self.last_seen_updated_at,
            "last_poll_at": self.last_poll_at,
            "requests": self.requests,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.path.parent,
            delete=False,
            prefix=f".{self.path.name}.",
            suffix=".tmp",
        ) as tmp:
            json.dump(payload, tmp, indent=2, sort_keys=True)
            tmp.write("\n")
            tmp_path = Path(tmp.name)
        tmp_path.replace(self.path)

    def stage(self) -> PollerState:
        staged = copy(self)
        staged.requests = self.requests.copy()
        return staged

    def commit(self, staged: PollerState) -> None:
        staged.save()
        self.requests = staged.requests
        self.last_seen_updated_at = staged.last_seen_updated_at
        self.last_poll_at = staged.last_poll_at

    def seen_updated_at(self, service_request_id: str) -> str | None:
        return self.requests.get(str(service_request_id))

    def should_emit(self, service_request_id: str, updated_datetime: str | None) -> bool:
        """Emit when the ID is new or the Open311 updated_datetime advanced."""
        request_id = str(service_request_id)
        previous = self.requests.get(request_id)
        if previous is None:
            return True
        if updated_datetime is None:
            return False
        return updated_datetime != previous

    def mark_emitted(self, service_request_id: str, updated_datetime: str | None) -> None:
        request_id = str(service_request_id)
        stamp = updated_datetime or ""
        self.requests[request_id] = stamp
        if stamp and (self.last_seen_updated_at is None or stamp > self.last_seen_updated_at):
            self.last_seen_updated_at = stamp

    def event_type(self, service_request_id: str) -> str:
        return "updated" if str(service_request_id) in self.requests else "created"
