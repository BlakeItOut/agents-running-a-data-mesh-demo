"""CLI entrypoint: python -m ingest.open311"""

from __future__ import annotations

import logging
import sys

from .client import Open311Client
from .config import load_config
from .poller import Open311Poller
from .producer import FileSink
from .state import PollerState


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config(argv)
    client = Open311Client(
        config.base_url,
        timeout_seconds=config.timeout_seconds,
        max_retries=config.max_retries,
        page_size=config.page_size,
    )
    state = PollerState(config.state_path, agency_id=config.agency_id)
    producer = FileSink(config.sink_path)
    poller = Open311Poller(
        client,
        state,
        producer,
        agency_id=config.agency_id,
        status=config.status,
        max_pages=config.max_pages,
    )
    poller.run(interval_seconds=config.interval_seconds, once=config.once)
    return 0


if __name__ == "__main__":
    sys.exit(main())
