"""Kafka producer sink (Confluent Cloud compatible).

Interface only until a cluster exists — construction validates config but
import of confluent_kafka is deferred so stdout/file mode needs no Kafka libs
beyond the optional dependency listed in requirements.txt.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from ..topics import (
    TERRAFORM_PUBLISH_TOPICS,
    TOPIC_TRIP_UPDATES,
    TOPIC_VEHICLE_POSITIONS,
    TOPIC_SERVICE_ALERTS,
)

logger = logging.getLogger(__name__)


class KafkaSink:
    """Produce JSON records to Detroit transit topics."""

    def __init__(
        self,
        *,
        bootstrap_servers: str | None,
        api_key: str | None = None,
        api_secret: str | None = None,
        client_id: str = "ddot-gtfsrt-poller",
        acks: str = "all",
        include_trip_updates: bool = False,
        producer: Any | None = None,
    ) -> None:
        assert isinstance(acks, str) and acks, "acks must be a non-empty string"
        assert isinstance(client_id, str) and client_id, "client_id must be a non-empty string"
        if not bootstrap_servers and producer is None:
            raise ValueError(
                "Kafka sink requires --kafka-bootstrap / KAFKA_BOOTSTRAP_SERVERS "
                "(or BOOTSTRAP_SERVERS)"
            )

        allowed = set(TERRAFORM_PUBLISH_TOPICS)
        if include_trip_updates:
            allowed.add(TOPIC_TRIP_UPDATES)
        self._allowed_topics = frozenset(allowed)
        assert self._allowed_topics, "publish topic set must be non-empty"
        assert isinstance(include_trip_updates, bool), "include_trip_updates must be a bool"

        if producer is not None:
            self._producer = producer
            return

        try:
            from confluent_kafka import Producer  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "confluent-kafka is required for --sink kafka. "
                "Install ingest/ddot_gtfsrt/requirements.txt"
            ) from exc

        conf: dict[str, Any] = {
            "bootstrap.servers": bootstrap_servers,
            "client.id": client_id,
            "acks": acks,
            "linger.ms": 50,
            "compression.type": "lz4",
        }
        if api_key and api_secret:
            conf.update(
                {
                    "security.protocol": "SASL_SSL",
                    "sasl.mechanisms": "PLAIN",
                    "sasl.username": api_key,
                    "sasl.password": api_secret,
                }
            )
        elif api_key or api_secret:
            raise ValueError("Both KAFKA_API_KEY and KAFKA_API_SECRET are required together")

        self._producer = Producer(conf)

    def emit(self, envelope: dict[str, Any]) -> None:
        assert isinstance(envelope, dict), "envelope must be a dict"
        assert {"topic", "feed", "key", "record"} <= set(envelope), (
            "envelope requires topic, feed, key, and record"
        )
        topic = envelope["topic"]
        if topic not in self._allowed_topics:
            logger.debug(
                "Skipping topic %s (not in allowed publish set %s)",
                topic,
                sorted(self._allowed_topics),
            )
            return

        payload = {
            "topic": topic,
            "feed": envelope["feed"],
            "key": envelope["key"],
            **envelope["record"],
        }
        value = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        key = str(envelope["key"]).encode("utf-8")

        def _delivery(err: Any, msg: Any) -> None:
            assert isinstance(topic, str) and topic, "delivery callback requires a topic"
            assert "key" in envelope, "delivery callback requires an envelope key"
            if err is not None:
                logger.error(
                    "Kafka delivery failed topic=%s key=%s error=%s",
                    topic,
                    envelope["key"],
                    err,
                )
            else:
                logger.debug(
                    "Kafka delivered topic=%s partition=%s offset=%s",
                    msg.topic(),
                    msg.partition(),
                    msg.offset(),
                )

        self._producer.produce(
            topic=topic,
            key=key,
            value=value,
            on_delivery=_delivery,
        )
        # Serve delivery callbacks without blocking every message
        self._producer.poll(0)

    def flush(self) -> None:
        assert self._producer is not None, "flush requires a producer"
        assert hasattr(self._producer, "flush"), "producer must expose flush"
        remaining = self._producer.flush(30)
        assert isinstance(remaining, int) and remaining >= 0, "flush leftover count must be a non-negative int"
        if remaining:
            logger.warning("Kafka flush timed out with %s message(s) still in queue", remaining)

    def close(self) -> None:
        assert self._producer is not None, "close requires a producer"
        assert hasattr(self._producer, "flush"), "producer must expose flush"
        self.flush()


# Re-export topic constants for callers/tests
PUBLISHABLE_TOPICS = (
    TOPIC_VEHICLE_POSITIONS,
    TOPIC_SERVICE_ALERTS,
    TOPIC_TRIP_UPDATES,
)
