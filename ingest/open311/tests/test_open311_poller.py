"""Unit tests for the Open311 poller using a recorded SeeClickFix sample response."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ingest.open311.client import Open311Client, Open311ClientError
from ingest.open311.normalize import normalize_request
from ingest.open311.poller import Open311Poller, process_requests
from ingest.open311.sinks.file import FileSink
from ingest.open311.state import PollerState
from ingest.open311.topics import FEED_REQUESTS, TOPIC_OPEN311_REQUESTS

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "requests_sample.json"


def load_fixture() -> list[dict]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


class MemorySink:
    def __init__(self) -> None:
        self.envelopes: list[dict] = []

    def emit(self, envelope: dict) -> None:
        self.envelopes.append(envelope)

    def flush(self) -> None:
        return None

    def close(self) -> None:
        return None

    @property
    def records(self) -> list[dict]:
        return [env["record"] for env in self.envelopes]


class NormalizeTests(unittest.TestCase):
    def test_normalize_maps_open311_fields(self) -> None:
        raw = load_fixture()[0]
        record = normalize_request(raw, agency_id="507", event_type="created", ingested_at="2026-12-12T00:00:00Z")
        self.assertEqual(record["source"], "seeclickfix.open311")
        self.assertEqual(record["agency_id"], "507")
        self.assertEqual(record["event_type"], "created")
        self.assertEqual(record["service_request_id"], str(raw["service_request_id"]))
        self.assertEqual(record["service_code"], str(raw["service_code"]))
        self.assertEqual(record["lon"], raw["long"])
        self.assertEqual(record["lat"], raw["lat"])
        self.assertEqual(record["status"], raw["status"])
        self.assertEqual(record["ingested_at"], "2026-12-12T00:00:00Z")
        self.assertNotIn("long", record)

    def test_normalize_converts_optional_text_and_rejects_nonfinite_coordinates(self) -> None:
        record = normalize_request(
            {"service_request_id": 7, "service_name": 10, "lat": "42.3", "long": "NaN"},
            event_type="created",
        )
        self.assertEqual(record["service_request_id"], "7")
        self.assertEqual(record["service_name"], "10")
        self.assertIsNone(record["status_notes"])
        self.assertEqual(record["lat"], 42.3)
        self.assertIsNone(record["lon"])
        for value in (float("inf"), "-Infinity", True, {}, "bad", 10**400):
            with self.subTest(value=value):
                record = normalize_request(
                    {"service_request_id": 7, "lat": value}, event_type="created"
                )
                self.assertIsNone(record["lat"])


class StateAndDedupeTests(unittest.TestCase):
    def test_first_pass_emits_all_as_created(self) -> None:
        fixture = load_fixture()
        state = PollerState(Path("/tmp/unused-open311-state.json"))
        sink = MemorySink()
        stats = process_requests(fixture, state, sink, ingested_at="2026-12-12T00:00:00Z")
        self.assertEqual(stats["created"], len(fixture))
        self.assertEqual(stats["updated"], 0)
        self.assertEqual(stats["skipped"], 0)
        self.assertEqual(len(sink.records), len(fixture))
        self.assertTrue(all(r["event_type"] == "created" for r in sink.records))
        self.assertEqual(len(state.requests), len(fixture))
        self.assertEqual(sink.envelopes[0]["topic"], TOPIC_OPEN311_REQUESTS)
        self.assertEqual(sink.envelopes[0]["feed"], FEED_REQUESTS)
        self.assertEqual(sink.envelopes[0]["key"], sink.records[0]["service_request_id"])

    def test_second_pass_skips_unchanged(self) -> None:
        fixture = load_fixture()
        state = PollerState(Path("/tmp/unused-open311-state.json"))
        sink = MemorySink()
        process_requests(fixture, state, sink, ingested_at="2026-12-12T00:00:00Z")
        sink.envelopes.clear()
        stats = process_requests(fixture, state, sink, ingested_at="2026-12-12T00:01:00Z")
        self.assertEqual(stats["created"], 0)
        self.assertEqual(stats["updated"], 0)
        self.assertEqual(stats["skipped"], len(fixture))
        self.assertEqual(sink.records, [])

    def test_updated_datetime_change_reemits_as_updated(self) -> None:
        fixture = load_fixture()
        state = PollerState(Path("/tmp/unused-open311-state.json"))
        sink = MemorySink()
        process_requests(fixture, state, sink, ingested_at="2026-12-12T00:00:00Z")
        sink.envelopes.clear()

        changed = dict(fixture[0])
        changed["status"] = "closed"
        changed["updated_datetime"] = "2026-12-12T12:00:00-05:00"
        stats = process_requests([changed], state, sink, ingested_at="2026-12-12T17:00:00Z")
        self.assertEqual(stats["updated"], 1)
        self.assertEqual(stats["created"], 0)
        self.assertEqual(len(sink.records), 1)
        self.assertEqual(sink.records[0]["event_type"], "updated")
        self.assertEqual(sink.records[0]["status"], "closed")
        self.assertEqual(
            state.seen_updated_at(str(changed["service_request_id"])),
            "2026-12-12T12:00:00-05:00",
        )


class StatePersistenceTests(unittest.TestCase):
    def test_state_round_trip(self) -> None:
        path = Path(self._tmp_path("state.json"))
        state = PollerState(path, agency_id="507")
        state.mark_emitted("111", "2026-12-11T10:00:00-05:00")
        state.last_poll_at = "2026-12-12T00:00:00Z"
        state.save()

        restored = PollerState(path)
        restored.load()
        self.assertEqual(restored.agency_id, "507")
        self.assertEqual(restored.seen_updated_at("111"), "2026-12-11T10:00:00-05:00")
        self.assertEqual(restored.last_seen_updated_at, "2026-12-11T10:00:00-05:00")
        self.assertEqual(restored.last_poll_at, "2026-12-12T00:00:00Z")
        self.assertFalse(restored.should_emit("111", "2026-12-11T10:00:00-05:00"))
        self.assertTrue(restored.should_emit("111", "2026-12-11T11:00:00-05:00"))
        self.assertTrue(restored.should_emit("222", "2026-12-11T10:00:00-05:00"))

    def _tmp_path(self, name: str) -> str:
        base = Path(__file__).parent / ".tmp"
        base.mkdir(exist_ok=True)
        return str(base / name)


class FileSinkTests(unittest.TestCase):
    def test_file_sink_appends_jsonl_by_topic(self) -> None:
        out_dir = Path(__file__).parent / ".tmp" / "out"
        if out_dir.exists():
            for child in out_dir.glob("*.jsonl"):
                child.unlink()
        sink = FileSink(out_dir)
        sink.emit(
            {
                "topic": TOPIC_OPEN311_REQUESTS,
                "feed": FEED_REQUESTS,
                "key": "1",
                "record": {"service_request_id": "1", "event_type": "created"},
            }
        )
        sink.emit(
            {
                "topic": TOPIC_OPEN311_REQUESTS,
                "feed": FEED_REQUESTS,
                "key": "2",
                "record": {"service_request_id": "2", "event_type": "updated"},
            }
        )
        sink.close()
        path = out_dir / "detroit.civic.open311.requests.jsonl"
        lines = path.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 2)
        first = json.loads(lines[0])
        self.assertEqual(first["topic"], TOPIC_OPEN311_REQUESTS)
        self.assertEqual(first["feed"], FEED_REQUESTS)
        self.assertEqual(first["key"], "1")
        self.assertEqual(first["service_request_id"], "1")
        self.assertEqual(json.loads(lines[1])["event_type"], "updated")


class ClientTests(unittest.TestCase):
    def test_fetch_requests_parses_fixture_bytes(self) -> None:
        fixture_bytes = FIXTURE_PATH.read_bytes()

        class FakeResponse:
            status = 200

            def read(self) -> bytes:
                return fixture_bytes

            def getcode(self) -> int:
                return 200

            def __enter__(self) -> FakeResponse:
                return self

            def __exit__(self, *args: object) -> None:
                return None

        calls: list[str] = []

        def fake_urlopen(request: object, timeout: float = 0) -> FakeResponse:
            url = request.full_url if hasattr(request, "full_url") else str(request)
            calls.append(url)
            return FakeResponse()

        client = Open311Client(
            "https://seeclickfix.com/open311/v2/507/requests.json",
            max_retries=0,
            page_size=5,
            opener=fake_urlopen,
        )
        rows = client.fetch_requests(updated_after="2026-12-11T00:00:00-05:00")
        self.assertEqual(len(rows), 5)
        self.assertIn("updated_after=2026-12-11T00%3A00%3A00-05%3A00", calls[0])
        self.assertIn("page_size=5", calls[0])

    def test_retries_then_succeeds(self) -> None:
        fixture_bytes = json.dumps(load_fixture()[:1]).encode("utf-8")
        attempts = {"n": 0}

        class FakeResponse:
            status = 200

            def read(self) -> bytes:
                return fixture_bytes

            def getcode(self) -> int:
                return 200

            def __enter__(self) -> FakeResponse:
                return self

            def __exit__(self, *args: object) -> None:
                return None

        def flaky_urlopen(request: object, timeout: float = 0) -> FakeResponse:
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise TimeoutError("simulated timeout")
            return FakeResponse()

        client = Open311Client(
            "https://seeclickfix.com/open311/v2/507/requests.json",
            max_retries=4,
            backoff_base_seconds=0.01,
            backoff_max_seconds=0.02,
            opener=flaky_urlopen,
        )
        rows = client.fetch_requests()
        self.assertEqual(len(rows), 1)
        self.assertEqual(attempts["n"], 3)

    def test_raises_after_exhausted_retries(self) -> None:
        def always_fail(request: object, timeout: float = 0) -> None:
            raise TimeoutError("down")

        client = Open311Client(
            "https://seeclickfix.com/open311/v2/507/requests.json",
            max_retries=1,
            backoff_base_seconds=0.01,
            backoff_max_seconds=0.01,
            opener=always_fail,
        )
        with self.assertRaises(Open311ClientError):
            client.fetch_requests()


class PollerIntegrationTests(unittest.TestCase):
    def test_poll_once_dedupes_locally_and_persists_without_api_cursor(self) -> None:
        fixture = load_fixture()
        state_path = Path(__file__).parent / ".tmp" / "poll_state.json"
        if state_path.exists():
            state_path.unlink()

        state = PollerState(state_path)
        state.mark_emitted(str(fixture[0]["service_request_id"]), fixture[0]["updated_datetime"])
        state.save()
        state.load()

        client = MagicMock()
        updated = dict(fixture[0])
        updated["updated_datetime"] = "2026-12-12T15:00:00-05:00"
        updated["status"] = "closed"
        brand_new = dict(fixture[1])
        brand_new["service_request_id"] = 99999999
        brand_new["updated_datetime"] = "2026-12-12T15:01:00-05:00"
        client.fetch_all_pages.return_value = [fixture[0], updated, brand_new]

        sink = MemorySink()
        poller = Open311Poller(client, state, sink, agency_id="507")
        stats = poller.poll_once()

        client.fetch_all_pages.assert_called_once_with(status=None, max_pages=20)
        self.assertEqual(stats["created"], 1)
        self.assertEqual(stats["updated"], 1)
        self.assertEqual(stats["skipped"], 1)
        self.assertTrue(state_path.exists())
        reloaded = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertIn("99999999", reloaded["requests"])
        self.assertEqual(reloaded["requests"][str(fixture[0]["service_request_id"])], "2026-12-12T15:00:00-05:00")


if __name__ == "__main__":
    unittest.main()
