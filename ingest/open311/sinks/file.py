"""Append JSON Lines under output_dir/<topic>.jsonl (same layout as DDOT FileSink)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, TextIO

MAX_OPEN_TOPIC_FILES = 32


def _safe_filename(topic: str) -> str:
    assert isinstance(topic, str), "topic must be a string"
    assert topic.strip(), "topic must be non-empty"
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", topic) + ".jsonl"
    assert "/" not in name and "\\" not in name, "filename must be a single path segment"
    return name


class FileSink:
    def __init__(self, output_dir: str | Path) -> None:
        assert output_dir is not None and str(output_dir).strip(), "output_dir is required"
        self._dir = Path(output_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._handles: dict[str, TextIO] = {}
        assert self._dir.is_dir(), "output directory must exist after mkdir"

    def emit(self, envelope: dict[str, Any]) -> None:
        assert isinstance(envelope, dict), "envelope must be a dict"
        assert {"topic", "feed", "key", "record"} <= set(envelope), (
            "envelope requires topic, feed, key, and record"
        )
        topic = envelope["topic"]
        handle = self._handles.get(topic)
        if handle is None:
            assert len(self._handles) < MAX_OPEN_TOPIC_FILES, "open topic files exceed the bound"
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
        assert isinstance(self._handles, dict), "handle map must be a dict"
        assert len(self._handles) <= MAX_OPEN_TOPIC_FILES, "open topic files exceed the bound"
        for handle in self._handles.values():
            handle.flush()

    def close(self) -> None:
        assert isinstance(self._handles, dict), "handle map must be a dict"
        self.flush()
        handles = list(self._handles.values())
        assert len(handles) <= MAX_OPEN_TOPIC_FILES, "open topic files exceed the bound"
        for handle in handles:
            handle.close()
        self._handles.clear()
