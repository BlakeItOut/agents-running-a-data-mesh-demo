"""Incremental Open311 poll loop with dedupe and durable state."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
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


@dataclass
class PollBatch:
    checkpoint: PollerState
    records: list[dict[str, Any]]
    stats: dict[str, int]

    @classmethod
    def prepare(
        cls,
        raw_requests: list[dict[str, Any]],
        state: PollerState,
        *,
        agency_id: str,
        ingested_at: str,
    ) -> PollBatch:
        checkpoint = state.stage()
        checkpoint.last_poll_at = ingested_at
        stats = {"fetched": len(raw_requests), "created": 0, "updated": 0, "skipped": 0}
        records: list[dict[str, Any]] = []
        ordered = sorted(
            raw_requests,
            key=lambda item: str(item.get("updated_datetime") or item.get("requested_datetime") or ""),
        )
        for raw in ordered:
            request_id = raw.get("service_request_id")
            if request_id is None:
                stats["skipped"] += 1
                logger.warning("skipping Open311 request without service_request_id")
                continue
            event_type = checkpoint.event_type(str(request_id))
            record = normalize_request(
                raw, agency_id=agency_id, event_type=event_type, ingested_at=ingested_at
            )
            updated_at = record["updated_datetime"]
            if not checkpoint.should_emit(record["service_request_id"], updated_at):
                stats["skipped"] += 1
                continue
            records.append(record)
            checkpoint.mark_emitted(record["service_request_id"], updated_at)
            stats[event_type] += 1
        return cls(checkpoint, records, stats)

    def deliver(self, state: PollerState, sink: RecordSink) -> dict[str, int]:
        for record in self.records:
            sink.emit(_envelope(record))
        sink.flush()
        state.commit(self.checkpoint)
        return self.stats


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
        self._pending: PollBatch | None = None

    def poll_once(self) -> dict[str, int]:
        """Fetch, dedupe, emit, and persist state. Returns emit counters."""
        tracer = get_tracer(__name__)
        cycles = poll_cycle_counter()
        emitted_metric = records_emitted_counter()
        cycles.add(1, {"feed": FEED_REQUESTS, "agency_id": self.agency_id})

        with tracer.start_as_current_span("open311.poll_cycle") as span:
            span.set_attribute("agency_id", self.agency_id)
            span.set_attribute("feed", FEED_REQUESTS)
            if self._pending is None:
                # Detroit ignores updated_after; dedupe the bounded scan locally.
                raw_requests = self.client.fetch_all_pages(
                    status=self.status,
                    max_pages=self.max_pages,
                )
                self._pending = PollBatch.prepare(
                    raw_requests,
                    self.state,
                    agency_id=self.agency_id,
                    ingested_at=_utcnow_iso(),
                )

            stats = self._pending.deliver(self.state, self.sink)
            self._pending = None

            emitted = stats["created"] + stats["updated"]
            emitted_metric.add(
                emitted,
                {"feed": FEED_REQUESTS, "agency_id": self.agency_id},
            )
            for name, count in stats.items():
                span.set_attribute(name, count)
            span.set_attribute("records_emitted", emitted)

            logger.info(
                "Open311 poll complete: fetched=%(fetched)s created=%(created)s "
                "updated=%(updated)s skipped=%(skipped)s",
                stats,
            )
            return stats

    def run(self, *, interval_seconds: float, once: bool = False) -> None:
        try:
            self.state.load()
            while True:
                try:
                    self.poll_once()
                except Exception:
                    if once:
                        raise
                    logger.exception("Open311 poll cycle failed; will retry after interval")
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
    """Run the same batch pipeline without an HTTP fetch."""
    batch = PollBatch.prepare(
        raw_requests,
        state,
        agency_id=agency_id,
        ingested_at=ingested_at or _utcnow_iso(),
    )
    return batch.deliver(state, sink)
