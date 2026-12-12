"""Producer interface and file sink used by ingest pollers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol


class Producer(Protocol):
    """Minimal emit interface so Kafka (or other) sinks can replace the file sink later."""

    def send(self, record: dict[str, Any]) -> None:
        """Emit one normalized record."""


class FileSink:
    """Append each record as one JSON line (JSONL)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def send(self, record: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
            handle.write("\n")
