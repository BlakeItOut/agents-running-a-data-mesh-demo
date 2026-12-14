"""Normalize SeeClickFix Open311 request payloads into a stable ingest record."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any


SOURCE = "seeclickfix.open311"
DEFAULT_AGENCY_ID = "507"


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _as_coordinate(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        coordinate = float(value)
    except (ValueError, OverflowError):
        return None
    return coordinate if math.isfinite(coordinate) else None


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
        "service_name": _as_str(raw.get("service_name")),
        "status": _as_str(raw.get("status")),
        "status_notes": _as_str(raw.get("status_notes")),
        "description": _as_str(raw.get("description")),
        "agency_responsible": _as_str(raw.get("agency_responsible")),
        "address": _as_str(raw.get("address")),
        "address_id": _as_str(raw.get("address_id")),
        "zipcode": _as_str(raw.get("zipcode")),
        "lat": _as_coordinate(raw.get("lat")),
        "lon": _as_coordinate(raw.get("long")),
        "media_url": _as_str(raw.get("media_url")),
        "requested_datetime": _as_str(raw.get("requested_datetime")),
        "updated_datetime": _as_str(raw.get("updated_datetime")),
        "expected_datetime": _as_str(raw.get("expected_datetime")),
        "service_notice": _as_str(raw.get("service_notice")),
        "ingested_at": ingested_at or _utcnow_iso(),
    }
