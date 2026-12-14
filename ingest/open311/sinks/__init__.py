"""Output sinks for normalized Open311 records (matches DDOT RecordSink shape)."""

from __future__ import annotations

from .base import RecordSink
from .file import FileSink
from .stdout import StdoutSink

__all__ = ["RecordSink", "FileSink", "StdoutSink", "build_sink"]


def build_sink(
    sink: str,
    *,
    output_dir: str = "out",
    kafka_client_config: dict[str, str] | None = None,
    verify_kafka: bool = False,
) -> RecordSink:
    assert isinstance(sink, str), "sink name must be a string"
    assert isinstance(output_dir, str) and output_dir, "output_dir must be a non-empty string"
    if sink == "stdout":
        return StdoutSink()
    if sink == "file":
        return FileSink(output_dir)
    if sink == "kafka":
        from .kafka import KafkaSink

        if kafka_client_config is None:
            raise ValueError("Kafka sink requires client configuration")
        return KafkaSink(kafka_client_config, verify=verify_kafka)
    raise ValueError(f"Unknown sink: {sink!r}")
