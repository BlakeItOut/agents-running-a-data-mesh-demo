"""Output sinks for normalized Open311 records (matches DDOT RecordSink shape)."""

from __future__ import annotations

from .base import RecordSink
from .file import FileSink
from .stdout import StdoutSink

__all__ = ["RecordSink", "FileSink", "StdoutSink", "build_sink"]


def build_sink(sink: str, *, output_dir: str = "out") -> RecordSink:
    if sink == "stdout":
        return StdoutSink()
    if sink == "file":
        return FileSink(output_dir)
    raise ValueError(f"Unknown sink: {sink!r}")
