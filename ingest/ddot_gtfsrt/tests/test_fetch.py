from __future__ import annotations

from typing import Any

import pytest

from ddot_gtfsrt.fetch import FeedFetchError, FeedFetcher


class _FakeHeaders(dict):
    def get(self, key: str, default: Any = None) -> Any:
        return super().get(key, default)


class _FakeResponse:
    def __init__(self, status: int, data: bytes, content_type: str = "application/x-google-protobuf"):
        self.status = status
        self.data = data
        self.headers = _FakeHeaders({"Content-Type": content_type})


class _FakeHttp:
    def __init__(self, responses: list[Any]):
        self.responses = list(responses)
        self.calls = 0

    def request(self, method: str, url: str):  # noqa: ARG002
        self.calls += 1
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_fetch_success_first_try() -> None:
    http = _FakeHttp([_FakeResponse(200, b"protobuf-bytes")])
    sleeps: list[float] = []
    fetcher = FeedFetcher(http=http, max_retries=3, sleeper=sleeps.append)  # type: ignore[arg-type]
    result = fetcher.fetch("https://example.test/vehicles")
    assert result.body == b"protobuf-bytes"
    assert result.attempts == 1
    assert sleeps == []


def test_fetch_retries_then_succeeds() -> None:
    http = _FakeHttp(
        [
            _FakeResponse(503, b"nope"),
            _FakeResponse(200, b"ok"),
        ]
    )
    sleeps: list[float] = []
    fetcher = FeedFetcher(
        http=http,  # type: ignore[arg-type]
        max_retries=3,
        backoff_base_seconds=1.0,
        backoff_max_seconds=1.0,
        sleeper=sleeps.append,
    )
    result = fetcher.fetch("https://example.test/vehicles")
    assert result.body == b"ok"
    assert result.attempts == 2
    assert len(sleeps) == 1


def test_fetch_exhausts_retries() -> None:
    http = _FakeHttp(
        [
            _FakeResponse(500, b"err"),
            _FakeResponse(500, b"err"),
            _FakeResponse(500, b"err"),
        ]
    )
    fetcher = FeedFetcher(
        http=http,  # type: ignore[arg-type]
        max_retries=2,
        backoff_base_seconds=0.01,
        backoff_max_seconds=0.01,
        sleeper=lambda _: None,
    )
    with pytest.raises(FeedFetchError) as exc:
        fetcher.fetch("https://example.test/vehicles")
    assert "exhausted retries" in str(exc.value)


def test_fetch_non_retriable_4xx() -> None:
    http = _FakeHttp([_FakeResponse(404, b"missing")])
    sleeps: list[float] = []
    fetcher = FeedFetcher(http=http, max_retries=5, sleeper=sleeps.append)  # type: ignore[arg-type]
    with pytest.raises(FeedFetchError):
        fetcher.fetch("https://example.test/vehicles")
    assert http.calls == 1
    assert sleeps == []
