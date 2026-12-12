from __future__ import annotations

from typing import Any

from ddot_gtfsrt.config import PollerConfig
from ddot_gtfsrt.fetch import FeedFetchError, FetchedFeed
from ddot_gtfsrt.poller import DdotPoller
from ddot_gtfsrt.topics import (
    TOPIC_SERVICE_ALERTS,
    TOPIC_TRIP_UPDATES,
    TOPIC_VEHICLE_POSITIONS,
)


class _ListSink:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def emit(self, envelope: dict[str, Any]) -> None:
        self.items.append(envelope)

    def flush(self) -> None:
        return None

    def close(self) -> None:
        return None


class _FakeFetcher:
    def __init__(self, payloads: dict[str, bytes] | Exception) -> None:
        self.payloads = payloads

    def fetch(self, url: str) -> FetchedFeed:
        if isinstance(self.payloads, Exception):
            raise self.payloads
        # Map URL path tail to feed key
        feed = url.rstrip("/").rsplit("/", 1)[-1]
        body = self.payloads[feed]
        return FetchedFeed(
            url=url,
            body=body,
            content_type="application/x-google-protobuf",
            status=200,
            attempts=1,
        )


def test_poller_emits_to_expected_topics(
    vehicles_pb: bytes, trips_pb: bytes, alerts_pb: bytes
) -> None:
    sink = _ListSink()
    config = PollerConfig(once=True, feeds=("vehicles", "trips", "alerts"), sink="stdout")
    poller = DdotPoller(
        config,
        fetcher=_FakeFetcher(  # type: ignore[arg-type]
            {"vehicles": vehicles_pb, "trips": trips_pb, "alerts": alerts_pb}
        ),
        sink=sink,
        sleeper=lambda _: None,
    )
    poller.run()
    topics = {e["topic"] for e in sink.items}
    assert TOPIC_VEHICLE_POSITIONS in topics
    assert TOPIC_SERVICE_ALERTS in topics
    assert TOPIC_TRIP_UPDATES in topics
    assert len(sink.items) == 3 + 2 + 2


def test_poller_survives_feed_outage(vehicles_pb: bytes) -> None:
    sink = _ListSink()

    class FlakyFetcher:
        def __init__(self) -> None:
            self.calls = 0

        def fetch(self, url: str) -> FetchedFeed:
            self.calls += 1
            if "trips" in url:
                raise FeedFetchError(url, "simulated outage")
            return FetchedFeed(
                url=url,
                body=vehicles_pb if "vehicles" in url else b"",
                content_type="application/x-google-protobuf",
                status=200,
                attempts=1,
            )

    # alerts will fail decode on empty body via our fake returning b"" — use vehicles only + trips fail
    config = PollerConfig(once=True, feeds=("vehicles", "trips"), sink="stdout")
    fetcher = FlakyFetcher()
    poller = DdotPoller(config, fetcher=fetcher, sink=sink, sleeper=lambda _: None)  # type: ignore[arg-type]
    stats = poller.run()
    assert stats.for_feed("vehicles").successes == 1
    assert stats.for_feed("trips").fetch_failures == 1
    assert all(e["topic"] == TOPIC_VEHICLE_POSITIONS for e in sink.items)
