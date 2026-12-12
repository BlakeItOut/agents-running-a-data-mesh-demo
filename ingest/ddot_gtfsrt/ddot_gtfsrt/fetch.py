"""HTTP fetch with retries and exponential backoff for GTFS-RT feeds."""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from typing import Callable

import urllib3
from urllib3.exceptions import HTTPError, MaxRetryError

from .otel_setup import get_tracer

logger = logging.getLogger(__name__)


class FeedFetchError(Exception):
    """Raised when a feed cannot be fetched after retries."""

    def __init__(self, url: str, message: str, *, retriable: bool = True):
        super().__init__(message)
        self.url = url
        self.retriable = retriable


@dataclass(frozen=True)
class FetchedFeed:
    url: str
    body: bytes
    content_type: str | None
    status: int
    attempts: int


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


class FeedFetcher:
    """Fetches GTFS-RT protobuf payloads with backoff on transient failures."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 15.0,
        max_retries: int = 5,
        backoff_base_seconds: float = 1.0,
        backoff_max_seconds: float = 60.0,
        user_agent: str = "ddot-gtfsrt-poller/0.1",
        http: urllib3.PoolManager | None = None,
        sleeper: Callable[[float], None] = _sleep,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self.backoff_max_seconds = backoff_max_seconds
        self.user_agent = user_agent
        self._http = http or urllib3.PoolManager(
            timeout=urllib3.Timeout(total=timeout_seconds),
            retries=False,
            headers={"User-Agent": user_agent, "Accept": "application/x-google-protobuf,*/*"},
        )
        self._sleeper = sleeper

    def fetch(self, url: str) -> FetchedFeed:
        tracer = get_tracer(__name__)
        with tracer.start_as_current_span("ddot.http.get") as span:
            span.set_attribute("http.url", url)
            span.set_attribute("http.method", "GET")
            last_error: Exception | None = None
            attempts = 0
            for attempt in range(self.max_retries + 1):
                attempts = attempt + 1
                span.set_attribute("http.attempt", attempts)
                try:
                    resp = self._http.request("GET", url)
                except (HTTPError, MaxRetryError, OSError) as exc:
                    last_error = exc
                    logger.warning(
                        "Feed fetch network error url=%s attempt=%s/%s error=%s",
                        url,
                        attempts,
                        self.max_retries + 1,
                        exc,
                    )
                    if attempt >= self.max_retries:
                        break
                    self._backoff(attempt)
                    continue

                status = int(resp.status)
                content_type = resp.headers.get("Content-Type")
                body = resp.data or b""
                span.set_attribute("http.status_code", status)

                if 200 <= status < 300:
                    if not body:
                        last_error = FeedFetchError(url, "empty body on HTTP 2xx", retriable=True)
                        logger.warning(
                            "Feed returned empty body url=%s attempt=%s/%s",
                            url,
                            attempts,
                            self.max_retries + 1,
                        )
                        if attempt >= self.max_retries:
                            break
                        self._backoff(attempt)
                        continue
                    return FetchedFeed(
                        url=url,
                        body=body,
                        content_type=content_type,
                        status=status,
                        attempts=attempts,
                    )

                retriable = status in {408, 425, 429, 500, 502, 503, 504}
                last_error = FeedFetchError(
                    url,
                    f"HTTP {status}",
                    retriable=retriable,
                )
                logger.warning(
                    "Feed HTTP error url=%s status=%s attempt=%s/%s retriable=%s",
                    url,
                    status,
                    attempts,
                    self.max_retries + 1,
                    retriable,
                )
                if not retriable or attempt >= self.max_retries:
                    break
                self._backoff(attempt)

            span.set_attribute("error", True)
            message = str(last_error) if last_error else "unknown fetch failure"
            raise FeedFetchError(url, f"exhausted retries ({attempts}): {message}")

    def _backoff(self, attempt: int) -> None:
        # Exponential backoff with full jitter
        ceiling = min(
            self.backoff_max_seconds,
            self.backoff_base_seconds * (2**attempt),
        )
        delay = random.uniform(0, ceiling)
        logger.debug("Backing off %.2fs before retry", delay)
        self._sleeper(delay)
