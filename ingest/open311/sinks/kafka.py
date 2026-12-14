"""Publish normalized request values and optionally verify their exact Kafka offsets."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from typing import Any

from ..topics import TOPIC_OPEN311_REQUESTS

Position = tuple[int, int]
WireRecord = tuple[bytes, bytes]
DELIVERY_TIMEOUT_SECONDS = 30.0
VERIFICATION_TIMEOUT_SECONDS = 30.0
MAX_KAFKA_BATCH = 20_000
JSON_TYPE_NAMES = {str: "string", float: "number", int: "number", type(None): "null"}


class KafkaSink:
    def __init__(
        self,
        client_config: dict[str, str],
        *,
        verify: bool = False,
    ) -> None:
        assert isinstance(client_config, dict) and client_config, "Kafka client config must be a non-empty mapping"
        assert isinstance(verify, bool), "verify must be a bool"
        try:
            import confluent_kafka
        except ImportError as exc:
            raise RuntimeError(
                "Install ingest/open311/requirements.txt to use the Kafka sink"
            ) from exc

        self._kafka = confluent_kafka
        self._config = {**client_config, "allow.auto.create.topics": False}
        self._producer = confluent_kafka.Producer(
            {
                **self._config,
                "client.id": "open311-poller",
                "enable.idempotence": True,
                "acks": "all",
                "message.timeout.ms": int(DELIVERY_TIMEOUT_SECONDS * 1000),
            }
        )
        self._verify = verify
        self._records: list[dict[str, Any]] = []

    def emit(self, envelope: dict[str, Any]) -> None:
        assert isinstance(envelope, dict) and "record" in envelope, "envelope must carry a record"
        assert isinstance(envelope["record"], dict), "Open311 record must be a mapping"
        self._records.append(envelope["record"])

    def flush(self) -> None:
        assert self._producer is not None, "flush requires a producer"
        assert isinstance(self._records, list), "buffered records must be a list"
        records, self._records = self._records, []
        if not records:
            if self._verify:
                print("open311_kafka_verified=0", flush=True)
            return

        batch = [
            (
                record["service_request_id"].encode("utf-8"),
                json.dumps(record, separators=(",", ":"), allow_nan=False).encode("utf-8"),
            )
            for record in records
        ]
        acknowledged: dict[Position, WireRecord] = {}
        failed = 0

        def delivery_callback(record: WireRecord) -> Callable[[Any, Any], None]:
            assert isinstance(record, tuple) and len(record) == 2, "wire record must be a key/value pair"
            assert all(isinstance(part, bytes) for part in record), "wire record parts must be bytes"

            def on_delivery(error: Any, message: Any) -> None:
                nonlocal failed
                assert failed >= 0, "failed delivery count cannot be negative"
                assert isinstance(record, tuple), "delivery callback must close over a wire record"
                if error is not None or message.partition() < 0 or message.offset() < 0:
                    failed += 1
                else:
                    acknowledged[(message.partition(), message.offset())] = record

            return on_delivery

        deadline = time.monotonic() + DELIVERY_TIMEOUT_SECONDS
        assert len(batch) <= MAX_KAFKA_BATCH, "Kafka batch exceeds the publish bound"
        for key, value in batch:
            on_delivery = delivery_callback((key, value))
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError("Kafka batch timed out while enqueueing records")
                try:
                    self._producer.produce(
                        TOPIC_OPEN311_REQUESTS, key=key, value=value, on_delivery=on_delivery
                    )
                except BufferError:
                    self._producer.poll(min(0.1, remaining))
                else:
                    self._producer.poll(0)
                    break

        remaining = self._producer.flush(max(0.0, deadline - time.monotonic()))
        if failed or remaining or len(acknowledged) != len(batch):
            raise RuntimeError(
                f"Kafka delivery incomplete: sent={len(batch)} acknowledged={len(acknowledged)} "
                f"failed={failed} remaining={remaining}"
            )

        if self._verify:
            verified = self.verify_offsets(acknowledged)
            shape = {
                name: JSON_TYPE_NAMES[type(value)] for name, value in json.loads(batch[0][1]).items()
            }
            print(f"open311_kafka_verified={verified}", flush=True)
            print(
                "open311_kafka_sample_shape=" + json.dumps(shape, separators=(",", ":")),
                flush=True,
            )

    def verify_offsets(self, acknowledged: Mapping[Position, WireRecord]) -> int:
        """Compare bytes at acknowledged partition/offset positions without committing offsets."""
        if not acknowledged:
            return 0
        assert len(acknowledged) <= MAX_KAFKA_BATCH, "verification set exceeds the publish bound"
        pending = dict(acknowledged)
        starts: dict[int, int] = {}
        assert len(pending) <= MAX_KAFKA_BATCH, "verification set exceeds the publish bound"
        for partition, offset in pending:
            starts[partition] = min(starts.get(partition, offset), offset)

        consumer = self._kafka.Consumer(
            {
                **self._config,
                "group.id": "open311-poller-verification",
                "enable.auto.commit": False,
                "enable.auto.offset.store": False,
                "auto.offset.reset": "error",
            }
        )
        deadline = time.monotonic() + VERIFICATION_TIMEOUT_SECONDS
        try:
            consumer.assign(
                [
                    self._kafka.TopicPartition(TOPIC_OPEN311_REQUESTS, partition, offset)
                    for partition, offset in starts.items()
                ]
            )
            while pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError(
                        f"Kafka read-back timed out: verified={len(acknowledged) - len(pending)} "
                        f"missing={len(pending)}"
                    )
                message = consumer.poll(min(1.0, remaining))
                if message is None:
                    continue
                if message.error() is not None:
                    raise RuntimeError(f"Kafka read-back failed: code={message.error().code()}")
                if message.topic() != TOPIC_OPEN311_REQUESTS:
                    continue
                position = (message.partition(), message.offset())
                if position not in pending:
                    continue
                if (message.key(), message.value()) != pending.pop(position):
                    raise RuntimeError(
                        f"Kafka read-back mismatch: partition={position[0]} offset={position[1]}"
                    )
        finally:
            consumer.close()
        return len(acknowledged)

    def close(self) -> None:
        assert isinstance(self._records, list), "buffered records must be a list"
        self._records.clear()
        self._producer = None
        assert self._producer is None, "close must drop the producer"
