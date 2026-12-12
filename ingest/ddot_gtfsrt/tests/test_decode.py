from __future__ import annotations

import pytest

from ddot_gtfsrt.decode import FeedDecodeError, decode_feed_message


def test_decode_vehicles_fixture(vehicles_pb: bytes) -> None:
    decoded = decode_feed_message(vehicles_pb, feed="vehicles")
    assert decoded.feed == "vehicles"
    assert decoded.entity_count == 3
    assert decoded.feed_timestamp > 0
    assert all(e.HasField("vehicle") for e in decoded.message.entity)


def test_decode_trips_fixture(trips_pb: bytes) -> None:
    decoded = decode_feed_message(trips_pb, feed="trips")
    assert decoded.entity_count == 2
    assert all(e.HasField("trip_update") for e in decoded.message.entity)


def test_decode_alerts_fixture(alerts_pb: bytes) -> None:
    decoded = decode_feed_message(alerts_pb, feed="alerts")
    assert decoded.entity_count == 2
    assert all(e.HasField("alert") for e in decoded.message.entity)


def test_decode_rejects_empty() -> None:
    with pytest.raises(FeedDecodeError):
        decode_feed_message(b"", feed="vehicles")


def test_decode_rejects_garbage() -> None:
    with pytest.raises(FeedDecodeError):
        decode_feed_message(b"not-a-protobuf", feed="vehicles")
