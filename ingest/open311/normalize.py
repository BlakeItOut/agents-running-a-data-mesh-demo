"""Normalize SeeClickFix Open311 request payloads into a stable ingest record."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


SOURCE = "seeclickfix.open311"
DEFAULT_AGENCY_ID = "507"


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_request(
    raw: dict[str, Any],
    *,
    agency_id: str = DEFAULT_AGENCY_ID,
    event_type: str,
    ingested_at: str | None = None,
) -> dict[str, Any]:
    """Map one Open311 GeoReport request object to the ingest record shape."""
    request_id = raw.get("service_request_id")
    if request_id is None:
        raise ValueError("service_request_id is required")

    return {
        "source": SOURCE,
        "agency_id": agency_id,
        "event_type": event_type,
        "service_request_id": str(request_id),
        "service_code": _as_str(raw.get("service_code")),
        "service_name": raw.get("service_name"),
        "status": raw.get("status"),
        "status_notes": raw.get("status_notes"),
        "description": raw.get("description"),
        "agency_responsible": raw.get("agency_responsible"),
        "address": raw.get("address"),
        "address_id": _as_str(raw.get("address_id")),
        "zipcode": _as_str(raw.get("zipcode")),
        "lat": raw.get("lat"),
        "lon": raw.get("long"),
        "media_url": raw.get("media_url"),
        "requested_datetime": raw.get("requested_datetime"),
        "updated_datetime": raw.get("updated_datetime"),
        "expected_datetime": raw.get("expected_datetime"),
        "service_notice": raw.get("service_notice"),
        "ingested_at": ingested_at or _utcnow_iso(),
    }
