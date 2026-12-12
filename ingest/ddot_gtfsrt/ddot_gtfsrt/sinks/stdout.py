"""Stdout JSON Lines sink — run before a Kafka cluster exists."""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO


class StdoutSink:
    def __init__(self, stream: TextIO | None = None) -> None:
        self._stream = stream or sys.stdout

    def emit(self, envelope: dict[str, Any]) -> None:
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
        try:
            self._stream.flush()
        except BrokenPipeError:
            raise SystemExit(0) from None

    def close(self) -> None:
        self.flush()
