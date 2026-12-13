"""Fetch and decode the public DDOT vehicle feed, then apply the Flink join keys."""

from __future__ import annotations

import threading
import time
import urllib.request
from datetime import datetime, timezone

VEHICLES_URL = "https://www.myddotbus.com/gtfsrt/vehicles"
USER_AGENT = "detroit-opportunity-scan/0.1"
# Detroit with padding. Positions outside this box are not drawn.
BBOX = (-83.40, 42.15, -82.80, 42.55)  # min lon, min lat, max lon, max lat
_CACHE_LOCK = threading.Lock()
_CACHE: tuple[float, list[dict], dict] | None = None
CACHE_SECONDS = 15.0


def _in_bbox(lat: float, lon: float) -> bool:
    min_lon, min_lat, max_lon, max_lat = BBOX
    return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon


def decode_vehicle_feed(body: bytes) -> tuple[list[dict], dict]:
    from google.transit import gtfs_realtime_pb2

    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(body)
    header_ts = int(feed.header.timestamp) if feed.header.timestamp else None
    records: list[dict] = []
    seen: set[str] = set()
    for entity in feed.entity:
        if entity.is_deleted or not entity.HasField("vehicle"):
            continue
        vehicle = entity.vehicle
        if not vehicle.HasField("position"):
            continue
        lat = float(vehicle.position.latitude)
        lon = float(vehicle.position.longitude)
        if not _in_bbox(lat, lon):
            continue
        vehicle_id = vehicle.vehicle.id if vehicle.HasField("vehicle") and vehicle.vehicle.id else entity.id
        if not vehicle_id or vehicle_id in seen:
            continue
        seen.add(vehicle_id)
        route_id = vehicle.trip.route_id if vehicle.HasField("trip") and vehicle.trip.route_id else None
        stop_id = vehicle.stop_id or None
        speed = float(vehicle.position.speed) if vehicle.position.HasField("speed") else None
        bearing = float(vehicle.position.bearing) if vehicle.position.HasField("bearing") else None
        records.append(
            {
                "vehicle_id": str(vehicle_id),
                "entity_id": entity.id,
                "lat": lat,
                "lon": lon,
                "route_id": str(route_id) if route_id else None,
                "stop_id": str(stop_id) if stop_id else None,
                "speed_mps": speed,
                "bearing": bearing,
                "timestamp": int(vehicle.timestamp) if vehicle.HasField("timestamp") else None,
            }
        )
    meta = {
        "url": VEHICLES_URL,
        "feed_timestamp": header_ts,
        "entity_count": len(feed.entity),
        "decoded_count": len(records),
    }
    return records, meta


def fetch_vehicle_feed(url: str = VEHICLES_URL, timeout: float = 15.0) -> tuple[list[dict], dict]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/x-google-protobuf"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read()
        status = getattr(response, "status", 200)
        content_type = response.headers.get("Content-Type", "")
    if status < 200 or status >= 300:
        raise RuntimeError(f"vehicle feed HTTP {status}")
    if body is None or len(body) == 0:
        raise RuntimeError("vehicle feed body was empty")
    records, meta = decode_vehicle_feed(body)
    meta["http_status"] = status
    meta["content_type"] = content_type
    meta["bytes"] = len(body)
    meta["fetched_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return records, meta


def get_vehicles(*, force: bool = False) -> tuple[list[dict], dict, str | None]:
    """Return decoded vehicles, meta, and an error string when the fetch fails.

    A failed fetch does not wipe a previous successful cache.
    """
    global _CACHE
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _CACHE
    if not force and cached is not None and now - cached[0] < CACHE_SECONDS:
        return cached[1], cached[2], None
    try:
        records, meta = fetch_vehicle_feed()
    except Exception as exc:  # network and decode are the boundary
        message = f"{type(exc).__name__}: {exc}"
        if cached is not None:
            stale = dict(cached[2])
            stale["stale"] = True
            return cached[1], stale, message
        return [], {"url": VEHICLES_URL, "fetched_at": None, "decoded_count": 0}, message
    with _CACHE_LOCK:
        _CACHE = (time.monotonic(), records, meta)
    return records, meta, None


def enrich_vehicles(
    records: list[dict],
    routes_by_id: dict[str, dict],
    gtfs_stops_by_id: dict[str, dict],
) -> list[dict]:
    """Same join keys as flink/sql/03_enrich_vehicle_positions.sql."""
    enriched: list[dict] = []
    for record in records:
        route = routes_by_id.get(record.get("route_id") or "")
        stop = gtfs_stops_by_id.get(record.get("stop_id") or "")
        enriched.append(
            {
                "vehicle_id": record["vehicle_id"],
                "lat": record["lat"],
                "lon": record["lon"],
                "route_id": record.get("route_id"),
                "route_short_name": (route or {}).get("route_short_name"),
                "route_long_name": (route or {}).get("route_long_name"),
                "route_color": (route or {}).get("route_color"),
                "stop_id": record.get("stop_id"),
                "stop_name": (stop or {}).get("stop_name"),
                "speed_mps": record.get("speed_mps"),
                "bearing": record.get("bearing"),
                "timestamp": record.get("timestamp"),
            }
        )
    return enriched
