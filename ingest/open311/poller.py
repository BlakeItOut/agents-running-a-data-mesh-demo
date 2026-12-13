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

MAX_REQUESTS_PER_POLL = 20_000
MAX_OPEN311_PAGES = 100


def _utcnow_iso() -> str:
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    assert stamp.endswith("Z"), "timestamp must be UTC Zulu"
    assert "T" in stamp and len(stamp) >= 20, "timestamp must be ISO-8601 with seconds"
    return stamp


def _envelope(record: dict[str, Any]) -> dict[str, Any]:
    assert isinstance(record, dict), "record must be a dict"
    assert record.get("service_request_id"), "record requires service_request_id"
    envelope = {
        "topic": TOPIC_OPEN311_REQUESTS,
        "feed": FEED_REQUESTS,
        "key": record["service_request_id"],
        "record": record,
    }
    assert envelope["topic"] == TOPIC_OPEN311_REQUESTS, "envelope topic must be the Open311 requests topic"
    assert envelope["key"], "envelope key must be non-empty"
    return envelope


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
        assert isinstance(raw_requests, list), "raw_requests must be a list"
        assert isinstance(agency_id, str) and agency_id, "agency_id must be a non-empty string"
        ordered = sorted(
            raw_requests,
            key=lambda item: str(item.get("updated_datetime") or item.get("requested_datetime") or ""),
        )
        assert len(ordered) <= MAX_REQUESTS_PER_POLL, "Open311 batch exceeds the poll bound"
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
        assert state is not None and sink is not None, "state and sink are required"
        assert len(self.records) <= MAX_REQUESTS_PER_POLL, "Open311 batch exceeds the poll bound"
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
        assert client is not None and state is not None and sink is not None, (
            "client, state, and sink are required"
        )
        assert isinstance(max_pages, int) and 1 <= max_pages <= MAX_OPEN311_PAGES, (
            "max_pages must sit inside the page cap"
        )
        assert isinstance(agency_id, str) and agency_id, "agency_id must be a non-empty string"
        self.client = client
        self.state = state
        self.sink = sink
        self.agency_id = agency_id
        self.status = status
        self.max_pages = max_pages
        self._pending: PollBatch | None = None

    def poll_once(self) -> dict[str, int]:
        """Fetch, dedupe, emit, and persist state. Returns emit counters."""
        assert isinstance(self.max_pages, int) and self.max_pages >= 1, "max_pages must be at least 1"
        assert self.sink is not None, "sink must exist before a poll"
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
                assert isinstance(raw_requests, list), "fetch_all_pages must return a list"
                assert len(raw_requests) <= MAX_REQUESTS_PER_POLL, "Open311 batch exceeds the poll bound"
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
            assert len(stats) <= 8, "poll stat map exceeds its bound"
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
        assert interval_seconds > 0 or once, "interval must be positive unless running once"
        assert self.sink is not None, "sink must exist before the poll loop"
        try:
            self.state.load()
            while True:
                try:
                    self.poll_once()
                except Exception:  # error-waiver: poll cycle logs and retries; once-mode re-raises the original fault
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
    assert isinstance(raw_requests, list), "raw_requests must be a list"
    assert state is not None and sink is not None, "state and sink are required"
    assert len(raw_requests) <= MAX_REQUESTS_PER_POLL, "Open311 batch exceeds the poll bound"
    batch = PollBatch.prepare(
        raw_requests,
        state,
        agency_id=agency_id,
        ingested_at=ingested_at or _utcnow_iso(),
    )
    return batch.deliver(state, sink)
