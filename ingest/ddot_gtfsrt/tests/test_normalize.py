from __future__ import annotations

from ddot_gtfsrt.decode import decode_feed_message
from ddot_gtfsrt.normalize import iter_normalized_records
from ddot_gtfsrt.topics import (
    TOPIC_SERVICE_ALERTS,
    TOPIC_TRIP_UPDATES,
    TOPIC_VEHICLE_POSITIONS,
)


def test_vehicle_records_map_to_terraform_topic(vehicles_pb: bytes) -> None:
    decoded = decode_feed_message(vehicles_pb, feed="vehicles")
    records = list(iter_normalized_records(decoded, ingest_ts="2026-12-12T00:00:00.000000Z"))
    assert len(records) == 3
    for envelope in records:
        assert envelope["topic"] == TOPIC_VEHICLE_POSITIONS
        assert envelope["feed"] == "vehicles"
        rec = envelope["record"]
        assert rec["agency_id"] == "DDOT"
        assert "latitude" in rec
        assert "longitude" in rec
        assert rec["ingest_ts"] == "2026-12-12T00:00:00.000000Z"
        assert envelope["key"]


def test_alert_records_map_to_service_alerts_topic(alerts_pb: bytes) -> None:
    decoded = decode_feed_message(alerts_pb, feed="alerts")
    records = list(iter_normalized_records(decoded, ingest_ts="2026-12-12T00:00:00.000000Z"))
    assert len(records) == 2
    for envelope in records:
        assert envelope["topic"] == TOPIC_SERVICE_ALERTS
        assert "header" in envelope["record"] or "header_text" in envelope["record"]
        assert envelope["record"]["agency_id"] == "DDOT"


def test_trip_records_use_provisional_topic(trips_pb: bytes) -> None:
    decoded = decode_feed_message(trips_pb, feed="trips")
    records = list(iter_normalized_records(decoded, ingest_ts="2026-12-12T00:00:00.000000Z"))
    assert len(records) == 2
    for envelope in records:
        assert envelope["topic"] == TOPIC_TRIP_UPDATES
        assert isinstance(envelope["record"]["stop_time_update"], list)
