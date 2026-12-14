"""Nearest DDOT stop on a route, as an equality key Flink can join.

GTFS-RT vehicle positions from DDOT carry route_id, latitude, and longitude.
They do not carry stop_id or current_stop_sequence. Joining trip_id to
stop_times by scheduled clock time is not sound for the static feed in the
mesh: that feed's feed_end_date is 2026-07-03, most live trip_ids are absent,
and the trips that do match sit kilometers from the bus.

The key the data supports is route_id plus position. This module builds a
compacted lookup whose Kafka key is

    {route_id}|{lat_cell}|{lon_cell}

with lat_cell = ROUND(latitude * SCALE) using half-away-from-zero, which
matches Confluent Flink CAST(ROUND(latitude * SCALE) AS BIGINT). Each cell
stores the stop on that route nearest the cell center.

SCALE and the Flink expression in flink/sql/03_enrich_vehicle_positions.sql
must stay the same. tools/dimensions/test_route_stop_cells.py checks that.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Mapping

# 0.001 degree cells. At Detroit that is about 111 m north-south and 82 m east-west.
SCALE = 1000
# Cover a bus that is several hundred meters from the nearest stop on its route.
RADIUS = 8
# cos(42.33°) so east-west degrees rank like north-south degrees.
LON_SCALE = 0.739

CELL_TOPIC = "detroit.transit.dim.gtfs_route_stop_cell"


@dataclass(frozen=True)
class StopPoint:
    stop_id: str
    stop_name: str | None
    lat: float
    lon: float


@dataclass(frozen=True)
class RouteStopCell:
    key: str
    route_id: str
    lat_cell: int
    lon_cell: int
    stop_id: str
    stop_name: str | None
    stop_lat: float
    stop_lon: float
    route_short_name: str | None = None
    route_long_name: str | None = None
    route_color: str | None = None

    def record(self) -> dict[str, object]:
        return {
            "route_id": self.route_id,
            "lat_cell": self.lat_cell,
            "lon_cell": self.lon_cell,
            "stop_id": self.stop_id,
            "stop_name": self.stop_name,
            "stop_lat": self.stop_lat,
            "stop_lon": self.stop_lon,
            "route_short_name": self.route_short_name,
            "route_long_name": self.route_long_name,
            "route_color": self.route_color,
            "scale": SCALE,
            "resolution": "nearest-stop-on-route",
        }


def cell_index(value: float, scale: int = SCALE) -> int:
    """Half-away-from-zero rounding, matching Flink ROUND for this join."""
    scaled = value * scale
    if scaled >= 0:
        return int(math.floor(scaled + 0.5))
    return int(math.ceil(scaled - 0.5))


def cell_key(route_id: str, lat: float, lon: float, scale: int = SCALE) -> str:
    return f"{route_id}|{cell_index(lat, scale)}|{cell_index(lon, scale)}"


def _rank_distance(lat: float, lon: float, stop: StopPoint) -> float:
    dlat = stop.lat - lat
    dlon = (stop.lon - lon) * LON_SCALE
    return dlat * dlat + dlon * dlon


def nearest_stop(
    route_id: str,
    lat: float,
    lon: float,
    stops_by_route: Mapping[str, Iterable[StopPoint]],
) -> StopPoint | None:
    points = stops_by_route.get(route_id) or ()
    best: StopPoint | None = None
    best_d: float | None = None
    for stop in points:
        dist = _rank_distance(lat, lon, stop)
        if best_d is None or dist < best_d:
            best = stop
            best_d = dist
    return best


def stops_by_route(
    trips: Iterable[Mapping[str, str]],
    stop_times: Iterable[Mapping[str, str]],
    stops: Iterable[Mapping[str, str]],
) -> dict[str, list[StopPoint]]:
    """Route membership from trips.txt + stop_times.txt, coordinates from stops.txt."""
    route_of: dict[str, str] = {}
    for trip in trips:
        trip_id = (trip.get("trip_id") or "").strip()
        route_id = (trip.get("route_id") or "").strip()
        if trip_id and route_id:
            route_of[trip_id] = route_id

    points: dict[str, StopPoint] = {}
    for row in stops:
        stop_id = (row.get("stop_id") or "").strip()
        if not stop_id:
            continue
        try:
            lat = float(row.get("stop_lat") or "")
            lon = float(row.get("stop_lon") or "")
        except ValueError:
            continue
        name = (row.get("stop_name") or "").strip() or None
        points[stop_id] = StopPoint(stop_id, name, lat, lon)

    grouped: dict[str, dict[str, StopPoint]] = {}
    for row in stop_times:
        trip_id = (row.get("trip_id") or "").strip()
        stop_id = (row.get("stop_id") or "").strip()
        route_id = route_of.get(trip_id)
        stop = points.get(stop_id)
        if not route_id or stop is None:
            continue
        grouped.setdefault(route_id, {})[stop_id] = stop
    return {route_id: list(stops_for.values()) for route_id, stops_for in grouped.items()}


def build_cells(
    stops_for_route: Mapping[str, list[StopPoint]],
    *,
    scale: int = SCALE,
    radius: int = RADIUS,
    routes: Mapping[str, Mapping[str, str]] | None = None,
) -> list[RouteStopCell]:
    """One cell per (route, lat cell, lon cell) near a stop on that route."""
    chosen: dict[tuple[str, int, int], tuple[float, StopPoint]] = {}
    for route_id, points in stops_for_route.items():
        for stop in points:
            center_lat = cell_index(stop.lat, scale)
            center_lon = cell_index(stop.lon, scale)
            for dlat in range(-radius, radius + 1):
                for dlon in range(-radius, radius + 1):
                    lat_cell = center_lat + dlat
                    lon_cell = center_lon + dlon
                    dist = _rank_distance(lat_cell / scale, lon_cell / scale, stop)
                    key = (route_id, lat_cell, lon_cell)
                    prev = chosen.get(key)
                    if prev is None or dist < prev[0]:
                        chosen[key] = (dist, stop)
    cells: list[RouteStopCell] = []
    for (route_id, lat_cell, lon_cell), (_dist, stop) in chosen.items():
        route = (routes or {}).get(route_id) or {}
        cells.append(
            RouteStopCell(
                key=f"{route_id}|{lat_cell}|{lon_cell}",
                route_id=route_id,
                lat_cell=lat_cell,
                lon_cell=lon_cell,
                stop_id=stop.stop_id,
                stop_name=stop.stop_name,
                stop_lat=stop.lat,
                stop_lon=stop.lon,
                route_short_name=(route.get("route_short_name") or "").strip() or None,
                route_long_name=(route.get("route_long_name") or "").strip() or None,
                route_color=(route.get("route_color") or "").strip() or None,
            )
        )
    cells.sort(key=lambda cell: cell.key)
    return cells


def lookup_cell(
    cells: Iterable[RouteStopCell],
    route_id: str,
    lat: float,
    lon: float,
    scale: int = SCALE,
) -> RouteStopCell | None:
    wanted = cell_key(route_id, lat, lon, scale)
    for cell in cells:
        if cell.key == wanted:
            return cell
    return None
