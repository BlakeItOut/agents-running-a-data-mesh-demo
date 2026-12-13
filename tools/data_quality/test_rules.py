import io
import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from fastavro import schemaless_writer
from jsonschema import Draft202012Validator, FormatChecker

from run import Assertions, INSIGHTS, VEHICLES, TopicPartition, assign_at_checkpoint, publish

NOW = 1797174300000
VEHICLE = {
    "vehicle_id": "bus-1", "latitude": 42.20, "longitude": -83.35,
    "event_ts": "2026-12-13T15:00:00Z", "bearing": 359.9, "speed": 35.0,
    "stop_id": "s1", "stop_name": "A stop", "stop_lat": 42.52, "stop_lon": -82.88,
}
ROUTE = {
    "kind": "steady", "signal": "steady", "agent_status": "SUCCESS", "summary": "Normal service",
    "route_id": "39", "window_start": "2026-12-13 14:54:00", "window_end": "2026-12-13 14:55:00",
    "vehicle_count": 1, "stop_count": 2, "avg_speed_mps": 0.0,
}


class StateAssertionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Assertions()

    def failed(self, topic, key, article, clock=NOW):
        return set(self.engine.violations(topic, key, article, clock)[0])

    def test_vehicle_limits_and_optional_stop(self):
        self.assertEqual(self.failed(VEHICLES, "bus", VEHICLE), set())
        optional = {name: None for name in ("stop_id", "stop_name", "stop_lat", "stop_lon", "speed", "bearing")}
        self.assertEqual(self.failed(VEHICLES, "bus", VEHICLE | optional), set())
        bad = VEHICLE | {
            "vehicle_id": " ", "latitude": 0.0, "longitude": 0.0,
            "stop_name": None, "speed": -1.0, "bearing": 360.0,
        }
        self.assertEqual(self.failed(VEHICLES, "bus", bad, NOW + 1), {
            "vehicle.id.required", "vehicle.position.detroit_bounds",
            "vehicle.stop.complete", "vehicle.speed.range",
            "vehicle.bearing.range", "vehicle.event_time.freshness",
        })
        self.assertEqual(self.failed(VEHICLES, "bus", VEHICLE | {"speed": float("nan")}), {"vehicle.speed.range"})
        self.assertEqual(self.failed(VEHICLES, "bus", VEHICLE | {"latitude": None, "event_ts": None}), {
            "vehicle.position.required", "vehicle.event_time.required",
        })
        self.assertEqual(self.failed(VEHICLES, "bus", VEHICLE, NOW - 330001), {"vehicle.event_time.freshness"})

    def test_insight_variants(self):
        self.assertEqual(self.failed(INSIGHTS, "route|39", ROUTE), set())
        self.assertEqual(self.failed(INSIGHTS, "route|39", ROUTE | {
            "route_id": None, "stop_count": -1, "avg_speed_mps": 36,
            "window_end": "2026-12-13 14:17:00",
        }), {
            "insight.route.fields.required", "insight.route.counts.range",
            "insight.route.speed.range", "insight.window.order", "insight.event_time.freshness",
        })
        for value in ("2026-12-13T15:04:59.123456Z", "1797174300"):
            alert = {"kind": "service_summary", "signal": "service_summary", "alert_header": "Detour",
                     "window_start": value, "agent_status": "SUCCESS", "summary": "Detour"}
            self.assertEqual(self.failed(INSIGHTS, "alert|123", alert), set())
            self.assertEqual(self.failed(INSIGHTS, "alert|123", alert | {"alert_header": "", "window_start": "bad"}), {
                "insight.alert.header.required", "insight.event_time.required",
            })

    def test_wire_to_canonical_ops_events(self):
        msg = Mock()
        msg.topic.return_value = VEHICLES
        msg.key.return_value = b"bus"
        msg.partition.return_value = 1
        msg.offset.return_value = 42
        msg.timestamp.return_value = (1, NOW + 1)
        msg.headers.return_value = None
        value = io.BytesIO()
        schemaless_writer(value, self.engine.writers[100001], VEHICLE | {"event_ts": NOW - 300000, "speed": 36.0})
        msg.value.return_value = b"\x00" + (100001).to_bytes(4, "big") + value.getvalue()
        events = list(self.engine.events(msg))
        schema = Path(__file__).resolve().parents[2] / "data-products/build-events/schemas/event-envelope.schema.json"
        validator = Draft202012Validator(json.loads(schema.read_text()), format_checker=FormatChecker())
        self.assertEqual({e["type"] for e in events}, {
            "dataquality.topic.freshness_breached", "dataquality.contract.validation_failed",
        })
        for event in events:
            validator.validate(event)
            self.assertIn(":1:42:", event["event_id"])
            print(event["type"], event["payload"]["signal"])
        msg.value.return_value = b"\x00\x00\x00\x00\x01bad"
        self.assertEqual(next(self.engine.events(msg))["payload"]["signal"], "record.wire.decodable")
        for header in (b"\x01", b"\x03"):
            msg.headers.return_value = [("op", header)]
            self.assertEqual(list(self.engine.events(msg)), [])
        msg.value.return_value = None
        self.assertEqual(list(self.engine.events(msg)), [])

    def test_initial_checkpoint_does_not_override_existing_offsets(self):
        consumer = Mock()
        consumer.committed.return_value = [TopicPartition(VEHICLES, 0, 7), TopicPartition(INSIGHTS, 0, -1001)]
        consumer.get_watermark_offsets.return_value = (0, 12)
        consumer.commit.return_value = [TopicPartition(INSIGHTS, 0, 12)]
        assign_at_checkpoint(consumer, [])
        self.assertEqual([p.offset for p in consumer.assign.call_args.args[0]], [7, 12])
        self.assertEqual([p.offset for p in consumer.commit.call_args.kwargs["offsets"]], [12])

    def test_unacknowledged_publication_fails(self):
        producer = Mock()
        producer.flush.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "before offset commit"):
            publish(producer, [{"event_id": "id"}])


if __name__ == "__main__":
    unittest.main()
