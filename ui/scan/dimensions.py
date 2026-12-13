"""Load portal and GTFS dimension snapshots and precompute walk-radius counts."""

from __future__ import annotations

import gzip
import json
import threading
from dataclasses import dataclass
from pathlib import Path

from .score import RADII_M
from .spatial import LAND_BANK, VACANT, Grid

VACANT_CLASSES = frozenset({"202", "302", "402"})
_CACHE_LOCK = threading.Lock()
_CACHE: dict[str, Dimensions] = {}


@dataclass
class Dimensions:
    schools: list[dict]
    stops: list[dict]
    routes_by_id: dict[str, dict]
    gtfs_stops_by_id: dict[str, dict]
    grid: Grid
    stats: dict[str, dict[int, dict]]
    sources: dict


def _load_json(path: Path) -> dict:
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    return json.loads(path.read_text(encoding="utf-8"))


def _envelope_meta(payload: dict, path: str) -> dict:
    return {
        "path": path,
        "retrieved_at": payload.get("retrieved_at"),
        "record_count": payload.get("record_count"),
        "source_service_url": payload.get("source_service_url"),
    }


def _school(raw: dict) -> dict | None:
    status = str(raw.get("entity_status") or "")
    if status and not status.lower().startswith("open"):
        return None
    lat = raw.get("lat")
    lon = raw.get("lon")
    if lat is None or lon is None:
        return None
    return {
        "id": str(raw.get("entity_id") or raw.get("object_id")),
        "name": raw.get("entity_name") or "School",
        "address": raw.get("address") or "",
        "zip_code": str(raw.get("zip_code") or ""),
        "lat": float(lat),
        "lon": float(lon),
        "status": status,
    }


def _portal_stop(raw: dict) -> dict | None:
    lat = raw.get("lat")
    lon = raw.get("lon")
    if lat is None or lon is None:
        return None
    return {
        "id": str(raw.get("bus_stop_id") or raw.get("object_id")),
        "name": raw.get("location") or raw.get("route_name") or "Bus stop",
        "route_number": raw.get("route_number"),
        "lat": float(lat),
        "lon": float(lon),
    }


def _parcel_kind(raw: dict) -> int:
    tax = str(raw.get("tax_status_description") or "").upper()
    if "LAND BANK" in tax:
        return LAND_BANK
    code = str(raw.get("property_class") or "").strip()
    if code in VACANT_CLASSES:
        return VACANT
    return 0


def precompute(schools: list[dict], grid: Grid, radii: tuple[int, ...] = RADII_M) -> dict:
    stats: dict[str, dict[int, dict]] = {}
    for school in schools:
        stats[school["id"]] = {
            radius: grid.summarize(school["lat"], school["lon"], radius)
            for radius in radii
        }
    return stats


def load_dimensions(repo_root: Path) -> Dimensions:
    dim = repo_root / "data" / "dimensions"
    schools_payload = _load_json(dim / "schools.json")
    stops_payload = _load_json(dim / "bus_stops.json")
    routes_payload = _load_json(dim / "gtfs_routes.json")
    gtfs_stops_payload = _load_json(dim / "gtfs_stops.json")
    parcels_payload = _load_json(dim / "parcels.json.gz")

    schools = [row for raw in schools_payload.get("records") or [] if (row := _school(raw))]
    stops = [row for raw in stops_payload.get("records") or [] if (row := _portal_stop(raw))]
    routes_by_id = {
        str(row.get("route_id")): row for row in routes_payload.get("records") or [] if row.get("route_id") is not None
    }
    gtfs_stops_by_id = {
        str(row.get("stop_id")): row
        for row in gtfs_stops_payload.get("records") or []
        if row.get("stop_id") is not None
    }

    grid = Grid()
    for stop in stops:
        grid.add(stop["lat"], stop["lon"], 0, stop["id"])
    indexed = 0
    for raw in parcels_payload.get("records") or []:
        kind = _parcel_kind(raw)
        if kind == 0:
            continue
        label = str(raw.get("parcel_number") or raw.get("object_id") or "")
        grid.add(raw.get("lat"), raw.get("lon"), kind, label)
        indexed += 1

    return Dimensions(
        schools=schools,
        stops=stops,
        routes_by_id=routes_by_id,
        gtfs_stops_by_id=gtfs_stops_by_id,
        grid=grid,
        stats=precompute(schools, grid),
        sources={
            "schools": _envelope_meta(schools_payload, "data/dimensions/schools.json"),
            "bus_stops": _envelope_meta(stops_payload, "data/dimensions/bus_stops.json"),
            "gtfs_routes": _envelope_meta(routes_payload, "data/dimensions/gtfs_routes.json"),
            "gtfs_stops": _envelope_meta(gtfs_stops_payload, "data/dimensions/gtfs_stops.json"),
            "parcels": {
                **_envelope_meta(parcels_payload, "data/dimensions/parcels.json.gz"),
                "indexed_land_bank_or_vacant": indexed,
            },
        },
    )


def get_dimensions(repo_root: Path) -> Dimensions:
    key = str(repo_root.resolve())
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
        if cached is not None:
            return cached
    loaded = load_dimensions(repo_root)
    with _CACHE_LOCK:
        _CACHE[key] = loaded
    return loaded
