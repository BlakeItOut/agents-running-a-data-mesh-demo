"""Append JSON Lines under output_dir/<topic>.jsonl (same layout as DDOT FileSink)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, TextIO


def _safe_filename(topic: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", topic) + ".jsonl"


class FileSink:
    def __init__(self, output_dir: str | Path) -> None:
        self._dir = Path(output_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._handles: dict[str, TextIO] = {}

    def emit(self, envelope: dict[str, Any]) -> None:
        topic = envelope["topic"]
        handle = self._handles.get(topic)
        if handle is None:
            path = self._dir / _safe_filename(topic)
            handle = path.open("a", encoding="utf-8")
            self._handles[topic] = handle
        line = {
            "topic": topic,
            "feed": envelope["feed"],
            "key": envelope["key"],
            **envelope["record"],
        }
        handle.write(json.dumps(line, separators=(",", ":"), ensure_ascii=False))
        handle.write("\n")

    def flush(self) -> None:
        for handle in self._handles.values():
            handle.flush()

    def close(self) -> None:
        self.flush()
        for handle in self._handles.values():
            handle.close()
        self._handles.clear()
