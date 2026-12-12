"""Incremental Open311 poll loop with dedupe and durable state."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

from .client import Open311Client
from .normalize import normalize_request
from .otel_setup import get_tracer, poll_cycle_counter, records_emitted_counter
from .sinks.base import RecordSink
from .state import PollerState
from .topics import FEED_REQUESTS, TOPIC_OPEN311_REQUESTS

logger = logging.getLogger(__name__)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _envelope(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "topic": TOPIC_OPEN311_REQUESTS,
        "feed": FEED_REQUESTS,
        "key": record["service_request_id"],
        "record": record,
    }


class Open311Poller:
    def __init__(
        self,
        client: Open311Client,
        state: PollerState,
        sink: RecordSink,
        *,
        agency_id: str = "507",
        status: str | None = None,
        max_pages: int = 20,
    ) -> None:
        self.client = client
        self.state = state
        self.sink = sink
        self.agency_id = agency_id
        self.status = status
        self.max_pages = max_pages

    def poll_once(self) -> dict[str, int]:
        """Fetch, dedupe, emit, and persist state. Returns emit counters."""
        tracer = get_tracer(__name__)
        cycles = poll_cycle_counter()
        emitted_metric = records_emitted_counter()
        cycles.add(1, {"feed": FEED_REQUESTS, "agency_id": self.agency_id})

        with tracer.start_as_current_span("open311.poll_cycle") as span:
            span.set_attribute("agency_id", self.agency_id)
            span.set_attribute("feed", FEED_REQUESTS)
            updated_after = self.state.last_seen_updated_at
            raw_requests = self.client.fetch_all_pages(
                updated_after=updated_after,
                status=self.status,
                max_pages=self.max_pages,
            )

            created = 0
            updated = 0
            skipped = 0
            ingested_at = _utcnow_iso()

            # Process oldest-first so last_seen advances monotonically within a cycle.
            ordered = sorted(
                raw_requests,
                key=lambda item: str(
                    item.get("updated_datetime") or item.get("requested_datetime") or ""
                ),
            )

            for raw in ordered:
                request_id = raw.get("service_request_id")
                if request_id is None:
                    skipped += 1
                    logger.warning("skipping request without service_request_id: %s", raw)
                    continue

                updated_datetime = raw.get("updated_datetime")
                updated_stamp = str(updated_datetime) if updated_datetime is not None else None
                if not self.state.should_emit(str(request_id), updated_stamp):
                    skipped += 1
                    continue

                event_type = self.state.event_type(str(request_id))
                record = normalize_request(
                    raw,
                    agency_id=self.agency_id,
                    event_type=event_type,
                    ingested_at=ingested_at,
                )
                self.sink.emit(_envelope(record))
                self.state.mark_emitted(str(request_id), updated_stamp)
                if event_type == "created":
                    created += 1
                else:
                    updated += 1

            self.sink.flush()
            self.state.last_poll_at = ingested_at
            self.state.save()

            emitted = created + updated
            emitted_metric.add(
                emitted,
                {"feed": FEED_REQUESTS, "agency_id": self.agency_id},
            )
            span.set_attribute("fetched", len(raw_requests))
            span.set_attribute("created", created)
            span.set_attribute("updated", updated)
            span.set_attribute("skipped", skipped)
            span.set_attribute("records_emitted", emitted)

            logger.info(
                "Open311 poll complete: fetched=%s created=%s updated=%s skipped=%s updated_after=%s",
                len(raw_requests),
                created,
                updated,
                skipped,
                updated_after,
            )
            return {
                "fetched": len(raw_requests),
                "created": created,
                "updated": updated,
                "skipped": skipped,
            }

    def run(self, *, interval_seconds: float, once: bool = False) -> None:
        self.state.load()
        try:
            while True:
                try:
                    self.poll_once()
                except Exception:
                    logger.exception("Open311 poll cycle failed; will retry after interval")
                    if once:
                        raise
                if once:
                    return
                time.sleep(interval_seconds)
        finally:
            self.sink.close()


def process_requests(
    raw_requests: list[dict[str, Any]],
    state: PollerState,
    sink: RecordSink,
    *,
    agency_id: str = "507",
    ingested_at: str | None = None,
) -> dict[str, int]:
    """Pure helper used by unit tests: normalize/dedupe/emit without HTTP."""
    created = 0
    updated = 0
    skipped = 0
    stamp = ingested_at or _utcnow_iso()
    ordered = sorted(
        raw_requests,
        key=lambda item: str(item.get("updated_datetime") or item.get("requested_datetime") or ""),
    )
    for raw in ordered:
        request_id = raw.get("service_request_id")
        if request_id is None:
            skipped += 1
            continue
        updated_datetime = raw.get("updated_datetime")
        updated_stamp = str(updated_datetime) if updated_datetime is not None else None
        if not state.should_emit(str(request_id), updated_stamp):
            skipped += 1
            continue
        event_type = state.event_type(str(request_id))
        record = normalize_request(
            raw,
            agency_id=agency_id,
            event_type=event_type,
            ingested_at=stamp,
        )
        sink.emit(_envelope(record))
        state.mark_emitted(str(request_id), updated_stamp)
        if event_type == "created":
            created += 1
        else:
            updated += 1
    sink.flush()
    state.last_poll_at = stamp
    state.save()
    return {
        "fetched": len(raw_requests),
        "created": created,
        "updated": updated,
        "skipped": skipped,
    }
