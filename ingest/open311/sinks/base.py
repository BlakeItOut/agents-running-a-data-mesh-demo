"""Sink interface (same contract as ingest/ddot_gtfsrt)."""

from __future__ import annotations

from typing import Any, Protocol


class RecordSink(Protocol):
    def emit(self, envelope: dict[str, Any]) -> None:  # assertion-waiver: Protocol stub; concrete sinks assert the envelope shape
        """Write one normalized envelope {topic, feed, key, record}."""

    def flush(self) -> None:  # assertion-waiver: Protocol stub; concrete sinks assert the buffer is open
        """Flush any buffered output."""

    def close(self) -> None:  # assertion-waiver: Protocol stub; concrete sinks assert resources are held
        """Release resources."""
