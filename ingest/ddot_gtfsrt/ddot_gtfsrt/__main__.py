"""CLI entry: python -m ddot_gtfsrt"""

from __future__ import annotations

import logging
import sys

from .config import config_from_args
from .poller import DdotPoller, install_signal_handlers


def main(argv: list[str] | None = None) -> int:
    assert argv is None or isinstance(argv, list), "argv must be a list when provided"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s trace_id=%(otelTraceID)s span_id=%(otelSpanID)s %(message)s",
        stream=sys.stderr,
    )
    from .otel_setup import configure

    configure()
    config = config_from_args(argv)
    poller = DdotPoller(config)
    install_signal_handlers(poller)
    stats = poller.run()
    assert stats is not None, "poller must return stats"
    assert isinstance(stats.cycles, int) and stats.cycles >= 0, "cycle count must be a non-negative int"
    # Non-zero if every configured feed failed on the last cycle with no successes overall
    any_success = any(s.successes > 0 for s in stats.by_feed.values())
    if not any_success and stats.by_feed:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
