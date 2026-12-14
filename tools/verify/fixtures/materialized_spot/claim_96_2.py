"""The 96-vehicle / 2-alert claim, as table rows.

PR #87's batch was 96 enriched vehicle positions matching 96 raw positions,
and 2 service-alert insights. This module is that claim as queried rows, not
as a log line. ``check_materialized_spot`` loads it as a fixture.
"""

from __future__ import annotations

FEED_SECONDS = 1734100463  # 2026-12-13T14:34:23Z
RAW_TOPIC = "detroit.transit.raw.vehicle_positions"


def build() -> dict:
    enriched = []
    raw = []
    for index in range(1, 97):
        vehicle_id = f"v{index:03d}"
        enriched.append(
            {
                "vehicle_id": vehicle_id,
                "route_id": str((index % 20) + 1),
                "event_ts": FEED_SECONDS * 1000,
                "feed_timestamp": FEED_SECONDS,
                "latitude": 42.33,
                "longitude": -83.05,
            }
        )
        raw.append(
            {
                "topic": RAW_TOPIC,
                "feed": "vehicles",
                "key": vehicle_id,
                "entity_id": vehicle_id,
                "agency_id": "DDOT",
                "is_deleted": False,
                "feed_timestamp": FEED_SECONDS,
                "ingest_ts": "2026-12-13T14:34:23Z",
                "vehicle_id": vehicle_id,
            }
        )
    insights = [
        {
            "kind": "steady",
            "signal": "steady",
            "route_id": "1",
            "vehicle_count": 96,
            "stop_count": 10,
            "alert_header": None,
            "agent_status": "SUCCESS",
            "window_start": "2026-12-13T14:34:00Z",
            "window_end": "2026-12-13T14:35:00Z",
        },
        {
            "kind": "service_summary",
            "signal": "service_summary",
            "route_id": None,
            "vehicle_count": None,
            "alert_header": "Detour on Grand River",
            "agent_status": "SUCCESS",
        },
        {
            "kind": "service_summary",
            "signal": "service_summary",
            "route_id": None,
            "vehicle_count": None,
            "alert_header": "Stop closed at Woodward",
            "agent_status": "SUCCESS",
        },
    ]
    return {
        "expect_vehicles": 96,
        "expect_alerts": 2,
        "enriched": enriched,
        "raw": raw,
        "insights": insights,
    }
