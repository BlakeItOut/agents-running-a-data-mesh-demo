"""Sink interface (same contract as ingest/ddot_gtfsrt)."""

from __future__ import annotations

from typing import Any, Protocol


class RecordSink(Protocol):
    def emit(self, envelope: dict[str, Any]) -> None:
        """Write one normalized envelope {topic, feed, key, record}."""

    def flush(self) -> None:
        """Flush any buffered output."""

    def close(self) -> None:
        """Release resources."""
