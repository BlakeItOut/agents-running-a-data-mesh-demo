"""Write one JSON envelope per line to stdout."""

from __future__ import annotations

import json
import sys
from typing import Any


class StdoutSink:
    def emit(self, envelope: dict[str, Any]) -> None:
        line = {
            "topic": envelope["topic"],
            "feed": envelope["feed"],
            "key": envelope["key"],
            **envelope["record"],
        }
        sys.stdout.write(json.dumps(line, separators=(",", ":"), ensure_ascii=False))
        sys.stdout.write("\n")

    def flush(self) -> None:
        sys.stdout.flush()

    def close(self) -> None:
        self.flush()
