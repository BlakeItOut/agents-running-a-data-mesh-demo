"""Grid index for walk-radius counts. Pure geometry, no I/O."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

EARTH_M = 6_371_000.0
LAND_BANK = 1
VACANT = 2


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


@dataclass(frozen=True)
class Point:
    lat: float
    lon: float
    kind: int
    label: str


class Grid:
    def __init__(self, cell_lat: float = 0.003, cell_lon: float = 0.004) -> None:
        self.cell_lat = cell_lat
        self.cell_lon = cell_lon
        self.cells: dict[tuple[int, int], list[Point]] = defaultdict(list)

    def add(self, lat: float | None, lon: float | None, kind: int, label: str) -> None:
        if lat is None or lon is None:
            return
        key = (math.floor(lat / self.cell_lat), math.floor(lon / self.cell_lon))
        self.cells[key].append(Point(float(lat), float(lon), kind, label))

    def _candidates(self, lat: float, lon: float, radius_m: float) -> list[Point]:
        dlat = radius_m / 111_320.0
        cos = max(0.2, math.cos(math.radians(lat)))
        dlon = radius_m / (111_320.0 * cos)
        # One extra cell so a point just across a boundary is still tested.
        lat0 = math.floor((lat - dlat) / self.cell_lat) - 1
        lat1 = math.floor((lat + dlat) / self.cell_lat) + 1
        lon0 = math.floor((lon - dlon) / self.cell_lon) - 1
        lon1 = math.floor((lon + dlon) / self.cell_lon) + 1
        found: list[Point] = []
        for i in range(lat0, lat1 + 1):
            for j in range(lon0, lon1 + 1):
                found.extend(self.cells.get((i, j), ()))
        return found

    def summarize(
        self,
        lat: float,
        lon: float,
        radius_m: float,
        *,
        example_limit: int = 3,
    ) -> dict:
        land_bank = 0
        vacant = 0
        stops = 0
        land_bank_examples: list[str] = []
        stop_examples: list[str] = []
        for point in self._candidates(lat, lon, radius_m):
            if haversine_m(lat, lon, point.lat, point.lon) > radius_m:
                continue
            if point.kind & LAND_BANK:
                land_bank += 1
                if len(land_bank_examples) < example_limit:
                    land_bank_examples.append(point.label)
            elif point.kind & VACANT:
                vacant += 1
            if point.kind == 0:
                stops += 1
                if len(stop_examples) < example_limit:
                    stop_examples.append(point.label)
        return {
            "land_bank_count": land_bank,
            "vacant_count": vacant,
            "stop_count": stops,
            "land_bank_examples": land_bank_examples,
            "stop_examples": stop_examples,
        }

    def sample(
        self,
        lat: float,
        lon: float,
        radius_m: float,
        *,
        kind_mask: int,
        limit: int,
    ) -> list[dict]:
        out: list[dict] = []
        for point in self._candidates(lat, lon, radius_m):
            if (point.kind & kind_mask) == 0:
                continue
            if haversine_m(lat, lon, point.lat, point.lon) > radius_m:
                continue
            out.append({"label": point.label, "lat": point.lat, "lon": point.lon})
            if len(out) >= limit:
                break
        return out
