"""Write one JSON envelope per line to stdout."""

from __future__ import annotations

import json
import sys
from typing import Any


class StdoutSink:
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
        sys.stdout.write(json.dumps(line, separators=(",", ":"), ensure_ascii=False))
        sys.stdout.write("\n")

    def flush(self) -> None:
        assert sys.stdout is not None, "stdout must exist"
        assert hasattr(sys.stdout, "flush"), "stdout must be flushable"
        sys.stdout.flush()

    def close(self) -> None:
        assert hasattr(sys.stdout, "write"), "stdout must be writable"
        assert hasattr(sys.stdout, "flush"), "stdout must be flushable"
        self.flush()
