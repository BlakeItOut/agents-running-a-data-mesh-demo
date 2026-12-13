"""Stdout JSON Lines sink — run before a Kafka cluster exists."""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO


class StdoutSink:
    def __init__(self, stream: TextIO | None = None) -> None:
        assert stream is None or hasattr(stream, "write"), "stream must be writable when injected"
        self._stream = stream or sys.stdout
        assert self._stream is not None and hasattr(self._stream, "write"), "stdout stream must be writable"

    def emit(self, envelope: dict[str, Any]) -> None:
        assert isinstance(envelope, dict), "envelope must be a dict"
        assert {"topic", "feed", "key", "record"} <= set(envelope), (
            "envelope requires topic, feed, key, and record"
        )
        line = {
            "topic": envelope["topic"],
            "feed": envelope["feed"],
            "key": envelope["key"],
            **envelope["record"],
        }
        try:
            self._stream.write(json.dumps(line, separators=(",", ":"), ensure_ascii=False))
            self._stream.write("\n")
        except BrokenPipeError:
            # Downstream closed early (e.g. `| head`); treat as clean stop.
            raise SystemExit(0) from None

    def flush(self) -> None:
        assert self._stream is not None, "stdout stream must exist"
        assert hasattr(self._stream, "flush"), "stream must be flushable"
        try:
            self._stream.flush()
        except BrokenPipeError:
            raise SystemExit(0) from None

    def close(self) -> None:
        assert self._stream is not None, "stdout stream must exist"
        assert hasattr(self._stream, "write"), "stream must be writable"
        self.flush()
