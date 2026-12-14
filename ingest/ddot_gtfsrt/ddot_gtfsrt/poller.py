"""Poll loop: fetch → decode → normalize → sink, with per-feed outage isolation."""

from __future__ import annotations

import logging
import signal
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .config import PollerConfig
from .decode import FeedDecodeError, decode_feed_message
from .fetch import FeedFetchError, FeedFetcher
from .normalize import iter_normalized_records
from .otel_setup import get_tracer, poll_cycle_counter, records_emitted_counter
from .sinks import RecordSink, build_sink

logger = logging.getLogger(__name__)

MAX_FEEDS_PER_CYCLE = 16
MAX_RECORDS_PER_FEED = 50_000
MAX_SUMMARY_FEEDS = 16


@dataclass
class FeedStats:
    polls: int = 0
    successes: int = 0
    fetch_failures: int = 0
    decode_failures: int = 0
    records_emitted: int = 0
    last_error: str | None = None
    consecutive_failures: int = 0


@dataclass
class PollerStats:
    cycles: int = 0
    by_feed: dict[str, FeedStats] = field(default_factory=dict)

    def for_feed(self, feed: str) -> FeedStats:
        assert isinstance(feed, str) and feed, "feed name must be a non-empty string"
        assert len(self.by_feed) < MAX_SUMMARY_FEEDS or feed in self.by_feed, (
            "feed stats map exceeded its bound"
        )
        if feed not in self.by_feed:
            self.by_feed[feed] = FeedStats()
        return self.by_feed[feed]


class DdotPoller:
    """DDOT GTFS-Realtime poller service."""

    def __init__(
        self,
        config: PollerConfig,
        *,
        fetcher: FeedFetcher | None = None,
        sink: RecordSink | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        assert isinstance(config, PollerConfig), "config must be a PollerConfig"
        assert config.interval_seconds > 0, "interval_seconds must be positive"
        assert config.feeds, "at least one feed is required"
        assert len(config.feeds) <= MAX_FEEDS_PER_CYCLE, "configured feeds exceed the cycle bound"
        self.config = config
        self.fetcher = fetcher or FeedFetcher(
            timeout_seconds=config.http_timeout_seconds,
            max_retries=config.max_retries,
            backoff_base_seconds=config.backoff_base_seconds,
            backoff_max_seconds=config.backoff_max_seconds,
            user_agent=config.user_agent,
        )
        self.sink = sink or build_sink(config)
        self._sleeper = sleeper
        self.stats = PollerStats()
        self._stop = False

    def request_stop(self, *_args: Any) -> None:
        # assertion-waiver: signal handler only sets the stop flag; loop bounds live on poll_feed
        logger.info("Stop requested; finishing current cycle")
        self._stop = True

    def poll_feed(self, feed: str) -> int:
        """Poll one feed. Returns number of records emitted. Never raises for outages."""
        assert isinstance(feed, str) and feed, "feed name must be a non-empty string"
        assert feed in self.config.feed_urls, "feed must have a configured URL"
        tracer = get_tracer(__name__)
        emitted_metric = records_emitted_counter()
        stats = self.stats.for_feed(feed)
        stats.polls += 1
        url = self.config.url_for(feed)

        with tracer.start_as_current_span("ddot.poll_feed") as span:
            span.set_attribute("feed", feed)
            span.set_attribute("http.url", url)
            try:
                fetched = self.fetcher.fetch(url)
            except FeedFetchError as exc:
                stats.fetch_failures += 1
                stats.consecutive_failures += 1
                stats.last_error = str(exc)
                span.set_attribute("error", True)
                span.set_attribute("error.type", "fetch")
                logger.error(
                    "Feed outage (fetch) feed=%s url=%s consecutive=%s error=%s",
                    feed,
                    url,
                    stats.consecutive_failures,
                    exc,
                )
                return 0

            try:
                decoded = decode_feed_message(fetched.body, feed=feed)
            except FeedDecodeError as exc:
                stats.decode_failures += 1
                stats.consecutive_failures += 1
                stats.last_error = str(exc)
                span.set_attribute("error", True)
                span.set_attribute("error.type", "decode")
                logger.error(
                    "Feed outage (decode) feed=%s consecutive=%s error=%s",
                    feed,
                    stats.consecutive_failures,
                    exc,
                )
                return 0

            emitted = 0
            for envelope in iter_normalized_records(decoded):
                assert emitted < MAX_RECORDS_PER_FEED, "normalized records exceeded the per-feed bound"
                self.sink.emit(envelope)
                emitted += 1

            self.sink.flush()
            stats.successes += 1
            stats.records_emitted += emitted
            stats.consecutive_failures = 0
            stats.last_error = None
            emitted_metric.add(emitted, {"feed": feed})
            span.set_attribute("records_emitted", emitted)
            span.set_attribute("entities", decoded.entity_count)
            logger.info(
                "Polled feed=%s entities=%s emitted=%s attempts=%s feed_ts=%s",
                feed,
                decoded.entity_count,
                emitted,
                fetched.attempts,
                decoded.feed_timestamp,
            )
            return emitted

    def run_cycle(self) -> int:
        assert self.sink is not None, "sink must exist for a poll cycle"
        tracer = get_tracer(__name__)
        cycles = poll_cycle_counter()
        cycles.add(1, {"service": "ddot_gtfsrt"})
        with tracer.start_as_current_span("ddot.poll_cycle") as span:
            total = 0
            self.stats.cycles += 1
            assert len(self.config.feeds) <= MAX_FEEDS_PER_CYCLE, "configured feeds exceed the cycle bound"
            for feed in self.config.feeds:
                if self._stop:
                    break
                total += self.poll_feed(feed)
            span.set_attribute("records_emitted", total)
            span.set_attribute("feeds", ",".join(self.config.feeds))
            return total

    def run(self) -> PollerStats:
        assert self.config.interval_seconds > 0, "interval_seconds must be positive"
        assert self.sink is not None, "sink must exist before the poll loop"
        logger.info(
            "Starting DDOT poller feeds=%s interval=%ss sink=%s once=%s",
            ",".join(self.config.feeds),
            self.config.interval_seconds,
            self.config.sink,
            self.config.once,
        )
        try:
            while not self._stop:
                self.run_cycle()
                if self.config.once or self._stop:
                    break
                self._sleeper(self.config.interval_seconds)
        finally:
            try:
                self.sink.close()
            except Exception:  # error-waiver: sink close must not replace the poll result after a cycle
                logger.exception("Error closing sink")
            self._log_summary()
        return self.stats

    def _log_summary(self) -> None:
        assert self.stats.cycles >= 0, "cycle count cannot be negative"
        assert len(self.stats.by_feed) <= MAX_SUMMARY_FEEDS, "summary feed map exceeds its bound"
        for feed, stats in self.stats.by_feed.items():
            logger.info(
                "Summary feed=%s polls=%s ok=%s fetch_fail=%s decode_fail=%s "
                "records=%s last_error=%s",
                feed,
                stats.polls,
                stats.successes,
                stats.fetch_failures,
                stats.decode_failures,
                stats.records_emitted,
                stats.last_error,
            )


def install_signal_handlers(poller: DdotPoller) -> None:
    assert poller is not None, "poller is required"
    assert callable(poller.request_stop), "poller must expose request_stop"
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, poller.request_stop)
        except (ValueError, OSError):
            # Not available on this platform / non-main thread
            pass
