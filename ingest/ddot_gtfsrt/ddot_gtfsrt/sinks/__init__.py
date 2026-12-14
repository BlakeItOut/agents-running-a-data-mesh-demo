"""Output sinks for normalized GTFS-RT records."""

from __future__ import annotations

from ..config import PollerConfig
from .base import RecordSink
from .file import FileSink
from .kafka import KafkaSink
from .stdout import StdoutSink


def build_sink(config: PollerConfig) -> RecordSink:
    assert config is not None, "PollerConfig is required"
    assert isinstance(config.sink, str), "sink name must be a string"
    if config.sink == "stdout":
        return StdoutSink()
    if config.sink == "file":
        return FileSink(config.output_dir)
    if config.sink == "kafka":
        return KafkaSink(
            bootstrap_servers=config.kafka_bootstrap,
            api_key=config.kafka_api_key,
            api_secret=config.kafka_api_secret,
            client_id=config.kafka_client_id,
            acks=config.kafka_acks,
            include_trip_updates=config.kafka_include_trip_updates,
        )
    raise ValueError(f"Unknown sink: {config.sink!r}")


__all__ = ["RecordSink", "StdoutSink", "FileSink", "KafkaSink", "build_sink"]
