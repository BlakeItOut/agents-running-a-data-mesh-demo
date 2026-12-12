from __future__ import annotations

import json
from pathlib import Path

from ddot_gtfsrt.sinks.file import FileSink
from ddot_gtfsrt.sinks.kafka import KafkaSink
from ddot_gtfsrt.sinks.stdout import StdoutSink
from ddot_gtfsrt.topics import TOPIC_SERVICE_ALERTS, TOPIC_TRIP_UPDATES, TOPIC_VEHICLE_POSITIONS


class _MemStream:
    def __init__(self) -> None:
        self.buf: list[str] = []

    def write(self, s: str) -> int:
        self.buf.append(s)
        return len(s)

    def flush(self) -> None:
        return None


class _FakeProducer:
    def __init__(self) -> None:
        self.messages: list[dict] = []
        self.flushed = False

    def produce(self, *, topic: str, key: bytes, value: bytes, on_delivery) -> None:  # noqa: ANN001
        self.messages.append({"topic": topic, "key": key, "value": value})
        on_delivery(None, _FakeMsg(topic))

    def poll(self, _timeout: float) -> None:
        return None

    def flush(self, _timeout: float) -> int:
        self.flushed = True
        return 0


class _FakeMsg:
    def __init__(self, topic: str) -> None:
        self._topic = topic

    def topic(self) -> str:
        return self._topic

    def partition(self) -> int:
        return 0

    def offset(self) -> int:
        return 1


def test_stdout_sink_writes_jsonl() -> None:
    stream = _MemStream()
    sink = StdoutSink(stream=stream)  # type: ignore[arg-type]
    sink.emit(
        {
            "topic": TOPIC_VEHICLE_POSITIONS,
            "feed": "vehicles",
            "key": "2305",
            "record": {"vehicle_id": "2305", "latitude": 42.3},
        }
    )
    sink.flush()
    line = "".join(stream.buf).strip()
    data = json.loads(line)
    assert data["topic"] == TOPIC_VEHICLE_POSITIONS
    assert data["vehicle_id"] == "2305"


def test_file_sink_writes_per_topic(tmp_path: Path) -> None:
    sink = FileSink(tmp_path)
    sink.emit(
        {
            "topic": TOPIC_VEHICLE_POSITIONS,
            "feed": "vehicles",
            "key": "1",
            "record": {"entity_id": "1"},
        }
    )
    sink.emit(
        {
            "topic": TOPIC_SERVICE_ALERTS,
            "feed": "alerts",
            "key": "a1",
            "record": {"entity_id": "a1"},
        }
    )
    sink.close()
    vp = tmp_path / f"{TOPIC_VEHICLE_POSITIONS}.jsonl"
    al = tmp_path / f"{TOPIC_SERVICE_ALERTS}.jsonl"
    assert vp.exists()
    assert al.exists()
    assert "entity_id" in vp.read_text(encoding="utf-8")


def test_kafka_sink_skips_provisional_trip_topic_by_default() -> None:
    producer = _FakeProducer()
    sink = KafkaSink(
        bootstrap_servers="localhost:9092",
        include_trip_updates=False,
        producer=producer,
    )
    sink.emit(
        {
            "topic": TOPIC_TRIP_UPDATES,
            "feed": "trips",
            "key": "t1",
            "record": {"trip_id": "t1"},
        }
    )
    sink.emit(
        {
            "topic": TOPIC_VEHICLE_POSITIONS,
            "feed": "vehicles",
            "key": "v1",
            "record": {"vehicle_id": "v1"},
        }
    )
    sink.flush()
    assert len(producer.messages) == 1
    assert producer.messages[0]["topic"] == TOPIC_VEHICLE_POSITIONS


def test_kafka_sink_can_include_trip_updates() -> None:
    producer = _FakeProducer()
    sink = KafkaSink(
        bootstrap_servers="localhost:9092",
        include_trip_updates=True,
        producer=producer,
    )
    sink.emit(
        {
            "topic": TOPIC_TRIP_UPDATES,
            "feed": "trips",
            "key": "t1",
            "record": {"trip_id": "t1"},
        }
    )
    assert len(producer.messages) == 1
