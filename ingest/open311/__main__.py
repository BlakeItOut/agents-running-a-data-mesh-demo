"""CLI entrypoint: python -m ingest.open311"""

from __future__ import annotations

import logging
import sys

from .client import Open311Client
from .config import load_config
from .poller import Open311Poller
from .sinks import build_sink
from .state import PollerState


def main(argv: list[str] | None = None) -> int:
    assert argv is None or isinstance(argv, list), "argv must be a list when provided"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s trace_id=%(otelTraceID)s span_id=%(otelSpanID)s %(message)s",
        stream=sys.stderr,
    )
    from .otel_setup import configure

    configure()
    config = load_config(argv)
    assert isinstance(config.agency_id, str) and config.agency_id, "agency_id must be non-empty"
    assert config.max_pages >= 1, "max_pages must be at least 1"
    client = Open311Client(
        config.base_url,
        timeout_seconds=config.timeout_seconds,
        max_retries=config.max_retries,
        page_size=config.page_size,
    )
    state = PollerState(config.state_path, agency_id=config.agency_id)
    sink = build_sink(
        config.sink,
        output_dir=config.output_dir,
        kafka_client_config=config.kafka_client_config,
        verify_kafka=config.verify_kafka,
    )
    poller = Open311Poller(
        client,
        state,
        sink,
        agency_id=config.agency_id,
        status=config.status,
        max_pages=config.max_pages,
    )
    poller.run(interval_seconds=config.interval_seconds, once=config.once)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
