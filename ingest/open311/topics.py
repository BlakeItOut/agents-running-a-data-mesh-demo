"""Topic and feed names for the Open311 poller."""

from __future__ import annotations

TOPIC_OPEN311_REQUESTS = "detroit.civic.open311.requests"

FEED_REQUESTS = "open311_requests"

FEED_TO_TOPIC: dict[str, str] = {
    FEED_REQUESTS: TOPIC_OPEN311_REQUESTS,
}

DEFAULT_BASE_URL = "https://seeclickfix.com/open311/v2/507/requests.json"
AGENCY_ID = "507"
