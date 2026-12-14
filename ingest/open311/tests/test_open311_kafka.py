from __future__ import annotations

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import confluent_kafka

from ingest.open311.config import load_config
from ingest.open311.poller import Open311Poller
from ingest.open311.sinks.kafka import KafkaSink
from ingest.open311.state import PollerState

TOPIC = "detroit.civic.open311.requests"
BOOTSTRAP = {"bootstrap.servers": "localhost:29092", "security.protocol": "PLAINTEXT"}
ROWS = [
    {
        "service_request_id": "réq-1",
        "updated_datetime": "2026-12-12T01:00:00Z",
        "description": "body not for logs",
        "lat": "42.3",
        "long": "not a coordinate",
    },
    {"service_request_id": 2, "updated_datetime": "2026-12-12T02:00:00Z"},
    {"service_request_id": 3, "updated_datetime": "2026-12-12T03:00:00Z"},
]


def message(partition: int, offset: int, key: bytes, value: bytes) -> Mock:
    record = Mock()
    record.topic.return_value = TOPIC
    record.partition.return_value = partition
    record.offset.return_value = offset
    record.error.return_value = None
    record.key.return_value = key
    record.value.return_value = value
    return record


class KafkaConfigTests(unittest.TestCase):
    def test_local_and_cloud_configs(self) -> None:
        with patch.dict(os.environ, {"KAFKA_BOOTSTRAP_SERVERS": "localhost:29092"}, clear=True):
            self.assertEqual(load_config(["--sink", "kafka"]).kafka_client_config, BOOTSTRAP)
        with patch.dict(
            os.environ,
            {
                "KAFKA_BOOTSTRAP_ENDPOINT": "SASL_SSL://example.confluent.cloud:9092",
                "KAFKA_API_KEY": "key",
                "KAFKA_API_SECRET": "secret",
            },
            clear=True,
        ):
            config = load_config(["--sink", "kafka"])
            self.assertEqual(
                config.kafka_client_config,
                {
                    "bootstrap.servers": "example.confluent.cloud:9092",
                    "security.protocol": "SASL_SSL",
                    "sasl.mechanism": "PLAIN",
                    "sasl.username": "key",
                    "sasl.password": "secret",
                },
            )
            self.assertNotIn("secret", repr(config))

    def test_invalid_kafka_config_fails_at_startup(self) -> None:
        for env in (
            {},
            {"KAFKA_BOOTSTRAP_SERVERS": "example.confluent.cloud:9092"},
            {"KAFKA_BOOTSTRAP_SERVERS": "localhost:29092", "KAFKA_API_KEY": "key"},
            {"KAFKA_BOOTSTRAP_SERVERS": "localhost:29092", "KAFKA_API_SECRET": "secret"},
            {"KAFKA_BOOTSTRAP_SERVERS": "SASL_SSL://localhost:29092"},
        ):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    load_config(["--sink", "kafka"])
                self.assertEqual(exc.exception.code, 2)

    def test_verification_requires_once_and_kafka(self) -> None:
        for args in (["--sink", "kafka"], ["--sink", "stdout", "--once"], ["--once"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()) as stderr:
                with self.assertRaises(SystemExit):
                    load_config([*args, "--verify-kafka"])
                self.assertIn("--verify-kafka requires --once --sink kafka", stderr.getvalue())

    def test_file_state_override_does_not_apply_to_kafka(self) -> None:
        with patch.dict(os.environ, {"KAFKA_BOOTSTRAP_SERVERS": "localhost:29092"}, clear=True):
            self.assertEqual(load_config([]).state_path, "data/open311/state.json")
            self.assertEqual(load_config(["--sink", "kafka"]).state_path, "data/open311/kafka-state.json")
            os.environ["OPEN311_STATE_PATH"] = "old-file-state.json"
            os.environ["OPEN311_KAFKA_STATE_PATH"] = "custom-kafka-state.json"
            self.assertEqual(load_config(["--sink", "stdout"]).state_path, "old-file-state.json")
            self.assertEqual(load_config(["--sink", "kafka"]).state_path, "custom-kafka-state.json")
            self.assertEqual(
                load_config(["--sink", "kafka", "--state-path", "cli-state.json"]).state_path,
                "cli-state.json",
            )


class KafkaPollerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.producer_cls = self.enterContext(patch.object(confluent_kafka, "Producer"))
        self.consumer_cls = self.enterContext(patch.object(confluent_kafka, "Consumer"))
        self.producer = self.producer_cls.return_value
        self.consumer = self.consumer_cls.return_value
        self.producer.flush.return_value = 0
        self.client = Mock()
        self.client.fetch_all_pages.return_value = ROWS
        self.state_path = Path(self.enterContext(TemporaryDirectory())) / "state.json"
        self.state = PollerState(self.state_path)

    def acknowledge(self, positions: list[tuple[int, int]], *, fail_index: int = -1) -> list[Mock]:
        calls = self.producer.produce.call_args_list[-len(positions):]
        records = []
        for index, (call, (partition, offset)) in enumerate(zip(calls, positions, strict=True)):
            self.assertEqual(call.args, (TOPIC,))
            record = message(partition, offset, call.kwargs["key"], call.kwargs["value"])
            records.append(record)
            call.kwargs["on_delivery"](Mock() if index == fail_index else None, record)
        return records

    def test_partial_delivery_retries_identical_batch_before_fetching_again(self) -> None:
        self.state.mark_emitted("previous", "2026-12-12T00:00:00Z")
        self.state.save()
        original = self.state_path.read_bytes()
        self.client.fetch_all_pages.side_effect = [ROWS, []]
        sink = KafkaSink(BOOTSTRAP)
        poller = Open311Poller(self.client, self.state, sink)

        def partial_failure(timeout: float) -> int:
            self.assertEqual(self.state_path.read_bytes(), original)
            self.acknowledge([(0, 5), (0, 6), (0, 7)], fail_index=1)
            return 0

        def success(timeout: float) -> int:
            if self.producer.produce.call_count:
                self.acknowledge([(0, 8), (0, 9), (0, 10)])
            return 0

        self.producer.flush.side_effect = partial_failure
        with self.assertRaisesRegex(RuntimeError, "acknowledged=2 failed=1"):
            poller.poll_once()
        self.assertEqual(self.state_path.read_bytes(), original)
        self.assertEqual(self.state.requests, {"previous": "2026-12-12T00:00:00Z"})
        first_payloads = [
            (call.kwargs["key"], call.kwargs["value"]) for call in self.producer.produce.call_args_list
        ]

        self.producer.produce.reset_mock()
        self.producer.flush.side_effect = success
        self.assertEqual(poller.poll_once()["created"], 3)
        self.client.fetch_all_pages.assert_called_once_with(status=None, max_pages=20)
        self.assertEqual(
            [(call.kwargs["key"], call.kwargs["value"]) for call in self.producer.produce.call_args_list],
            first_payloads,
        )
        persisted = PollerState(self.state_path)
        persisted.load()
        self.assertEqual(set(persisted.requests), {"previous", "réq-1", "2", "3"})
        self.assertEqual(persisted.last_seen_updated_at, "2026-12-12T03:00:00Z")
        self.producer.produce.reset_mock()
        self.assertEqual(poller.poll_once()["fetched"], 0)
        self.assertEqual(self.client.fetch_all_pages.call_count, 2)
        self.assertEqual(self.client.fetch_all_pages.call_args.kwargs, {"status": None, "max_pages": 20})

    def test_no_checkpoint_when_flush_did_not_receive_callbacks(self) -> None:
        poller = Open311Poller(self.client, self.state, KafkaSink(BOOTSTRAP))
        with self.assertRaisesRegex(RuntimeError, "acknowledged=0"):
            poller.poll_once()
        self.assertFalse(self.state_path.exists())
        self.assertIsNone(self.state.last_seen_updated_at)

    def test_exact_offsets_verify_flat_record_and_report_safe_shape(self) -> None:
        def serve_broker(timeout: float) -> int:
            a, b, c = self.acknowledge([(2, 48), (0, 19), (2, 50)])
            self.consumer.poll.side_effect = [b, a, message(2, 49, b"other", b"unrelated"), c]
            return 0

        self.producer.flush.side_effect = serve_broker
        poller = Open311Poller(self.client, self.state, KafkaSink(BOOTSTRAP, verify=True))
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(poller.poll_once()["created"], 3)
        self.assertTrue(self.state_path.exists())
        self.assertTrue(self.producer_cls.call_args.args[0]["enable.idempotence"])
        consumer_config = self.consumer_cls.call_args.args[0]
        self.assertEqual(consumer_config["bootstrap.servers"], BOOTSTRAP["bootstrap.servers"])
        self.assertFalse(consumer_config["enable.auto.commit"])
        self.assertFalse(consumer_config["enable.auto.offset.store"])
        assignments = self.consumer.assign.call_args.args[0]
        self.assertEqual(
            {(pos.topic, pos.partition, pos.offset) for pos in assignments},
            {(TOPIC, 2, 48), (TOPIC, 0, 19)},
        )
        self.consumer.close.assert_called_once()

        sent = self.producer.produce.call_args_list[0].kwargs
        self.assertEqual(sent["key"], "réq-1".encode("utf-8"))
        value = json.loads(sent["value"])
        self.assertEqual(value["service_request_id"], "réq-1")
        self.assertEqual(value["description"], "body not for logs")
        self.assertEqual(value["lat"], 42.3)
        self.assertIsNone(value["lon"])
        self.assertEqual(
            set(value),
            {
                "source", "agency_id", "event_type", "service_request_id", "service_code",
                "service_name", "status", "status_notes", "description", "agency_responsible",
                "address", "address_id", "zipcode", "lat", "lon", "media_url",
                "requested_datetime", "updated_datetime", "expected_datetime", "service_notice",
                "ingested_at",
            },
        )
        lines = stdout.getvalue().splitlines()
        self.assertEqual(lines[0], "open311_kafka_verified=3")
        self.assertTrue(lines[1].startswith("open311_kafka_sample_shape="))
        shape = json.loads(lines[1].split("=", 1)[1])
        self.assertEqual(set(shape), set(value))
        self.assertEqual(shape["service_request_id"], "string")
        self.assertEqual(shape["lat"], "number")
        self.assertEqual(shape["lon"], "null")
        self.assertNotIn("body not for logs", stdout.getvalue())
        self.assertNotIn("réq-1", stdout.getvalue())

    def test_byte_mismatch_at_acknowledged_position_prevents_checkpoint(self) -> None:
        self.client.fetch_all_pages.return_value = ROWS[:1]
        for column in ("key", "value"):
            with self.subTest(column=column):
                def serve_broker(timeout: float) -> int:
                    records = self.acknowledge([(0, 12)])
                    field = getattr(records[0], column)
                    field.return_value += b" "
                    self.consumer.poll.return_value = records[0]
                    return 0

                self.producer.flush.side_effect = serve_broker
                poller = Open311Poller(self.client, self.state, KafkaSink(BOOTSTRAP, verify=True))
                with redirect_stdout(io.StringIO()) as stdout:
                    with self.assertRaisesRegex(RuntimeError, "Kafka read-back mismatch"):
                        poller.poll_once()
                self.assertEqual(stdout.getvalue(), "")
                self.assertFalse(self.state_path.exists())

    def test_exact_readback_is_bounded_and_closes_on_timeout(self) -> None:
        sink = KafkaSink(BOOTSTRAP)
        with patch("ingest.open311.sinks.kafka.VERIFICATION_TIMEOUT_SECONDS", 0):
            with self.assertRaisesRegex(RuntimeError, "verified=0 missing=1"):
                sink.verify_offsets({(1, 25): (b"id", b"value")})
        self.consumer.close.assert_called_once()

    def test_zero_new_rows_prints_count_but_no_shape_and_never_consumes(self) -> None:
        self.client.fetch_all_pages.return_value = []
        poller = Open311Poller(self.client, self.state, KafkaSink(BOOTSTRAP, verify=True))
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(poller.poll_once()["created"], 0)
        self.assertEqual(stdout.getvalue(), "open311_kafka_verified=0\n")
        self.producer.produce.assert_not_called()
        self.consumer_cls.assert_not_called()

    def test_malformed_row_logs_do_not_include_raw_payload(self) -> None:
        self.client.fetch_all_pages.return_value = [{"description": "body not for logs"}]
        poller = Open311Poller(self.client, self.state, KafkaSink(BOOTSTRAP))
        with self.assertLogs("ingest.open311.poller") as logs:
            self.assertEqual(poller.poll_once()["skipped"], 1)
        self.assertNotIn("body not for logs", "\n".join(logs.output))
