"""Topic / feed names for the Open311 poller (provisional until Terraform adds civic topics)."""

from __future__ import annotations

# Provisional raw topic — file/stdout always; Kafka when a civic topic lands in Terraform.
TOPIC_OPEN311_REQUESTS = "detroit.civic.raw.open311_requests"

FEED_REQUESTS = "open311_requests"

FEED_TO_TOPIC: dict[str, str] = {
    FEED_REQUESTS: TOPIC_OPEN311_REQUESTS,
}

DEFAULT_BASE_URL = "https://seeclickfix.com/open311/v2/507/requests.json"
AGENCY_ID = "507"
