"""HTTP client for SeeClickFix Open311 with retries and exponential backoff."""

from __future__ import annotations

import json
import logging
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from .otel_setup import get_tracer

logger = logging.getLogger(__name__)

DEFAULT_USER_AGENT = "detroit-open311-poller/0.1 (+https://github.com/BlakeItOut/agents-running-a-data-mesh-demo)"


class Open311ClientError(RuntimeError):
    """Raised when the Open311 endpoint cannot be fetched after retries."""


class Open311Client:
    def __init__(
        self,
        base_url: str,
        *,
        timeout_seconds: float = 30.0,
        max_retries: int = 5,
        backoff_base_seconds: float = 0.5,
        backoff_max_seconds: float = 30.0,
        page_size: int = 100,
        user_agent: str = DEFAULT_USER_AGENT,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.base_url = base_url
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self.backoff_max_seconds = backoff_max_seconds
        self.page_size = page_size
        self.user_agent = user_agent
        self._urlopen = opener or urllib.request.urlopen

    def fetch_requests(
        self,
        *,
        updated_after: str | None = None,
        status: str | None = None,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        params: dict[str, str] = {
            "page_size": str(self.page_size),
            "page": str(page),
        }
        if updated_after:
            params["updated_after"] = updated_after
        if status:
            params["status"] = status

        url = self._build_url(params)
        payload = self._get_json(url)
        if not isinstance(payload, list):
            raise Open311ClientError(f"expected JSON array from {url}, got {type(payload).__name__}")
        return [item for item in payload if isinstance(item, dict)]

    def fetch_all_pages(
        self,
        *,
        updated_after: str | None = None,
        status: str | None = None,
        max_pages: int = 20,
    ) -> list[dict[str, Any]]:
        """Fetch successive pages until a short page or max_pages is hit."""
        collected: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            batch = self.fetch_requests(
                updated_after=updated_after,
                status=status,
                page=page,
            )
            collected.extend(batch)
            if len(batch) < self.page_size:
                break
        return collected

    def _build_url(self, params: dict[str, str]) -> str:
        parsed = urllib.parse.urlparse(self.base_url)
        existing = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        merged = dict(existing)
        merged.update(params)
        query = urllib.parse.urlencode(merged)
        return urllib.parse.urlunparse(parsed._replace(query=query))

    def _get_json(self, url: str) -> Any:
        tracer = get_tracer(__name__)
        with tracer.start_as_current_span("open311.http.get") as span:
            span.set_attribute("http.url", url)
            span.set_attribute("http.method", "GET")
            last_error: Exception | None = None
            for attempt in range(self.max_retries + 1):
                span.set_attribute("http.attempt", attempt + 1)
                try:
                    request = urllib.request.Request(
                        url,
                        headers={
                            "Accept": "application/json",
                            "User-Agent": self.user_agent,
                        },
                        method="GET",
                    )
                    with self._urlopen(request, timeout=self.timeout_seconds) as response:
                        status = getattr(response, "status", None) or response.getcode()
                        body = response.read()
                    span.set_attribute("http.status_code", int(status))
                    if status >= 400:
                        raise Open311ClientError(f"HTTP {status} from {url}")
                    return json.loads(body.decode("utf-8"))
                except (
                    urllib.error.HTTPError,
                    urllib.error.URLError,
                    TimeoutError,
                    json.JSONDecodeError,
                    Open311ClientError,
                ) as exc:
                    last_error = exc
                    if attempt >= self.max_retries:
                        break
                    delay = min(
                        self.backoff_max_seconds,
                        self.backoff_base_seconds * (2**attempt),
                    )
                    delay *= 1.0 + random.random() * 0.25
                    logger.warning(
                        "Open311 fetch failed (attempt %s/%s): %s; retrying in %.2fs",
                        attempt + 1,
                        self.max_retries + 1,
                        exc,
                        delay,
                    )
                    time.sleep(delay)
            span.set_attribute("error", True)
            raise Open311ClientError(f"failed to fetch {url}: {last_error}") from last_error
