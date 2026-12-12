#!/usr/bin/env python3
"""Load DDOT bus stop geometry from the City of Detroit open data portal.

Idempotent: overwrites data/dimensions/bus_stops.json with a normalized
snapshot sorted by bus_stop_id.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from arcgis import (
    fetch_all_features,
    point_xy,
    snapshot_envelope,
    utc_now_iso,
    write_json_snapshot,
)

# City of Detroit Open Data — DDOT Bus Stops
LAYER_URL = (
    "https://services2.arcgis.com/qvkbeam7Wirps6zC/ArcGIS/rest/services/"
    "DDOT_Bus_Stops/FeatureServer/0"
)

OUT_FIELDS = (
    "ObjectId,bus_stop_id,location,direction,route_number,route_name,"
    "has_benches,has_trash_cans,has_shelters,longitude,latitude"
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO_ROOT / "data" / "dimensions" / "bus_stops.json"


def normalize(feature: dict) -> dict | None:
    attrs = feature.get("attributes") or {}
    lon, lat = point_xy(feature.get("geometry"))
    # Prefer authoritative lon/lat columns when geometry is missing.
    if lon is None and attrs.get("longitude") is not None:
        lon = float(attrs["longitude"])
    if lat is None and attrs.get("latitude") is not None:
        lat = float(attrs["latitude"])
    stop_id = attrs.get("bus_stop_id")
    if stop_id is None:
        return None
    return {
        "object_id": attrs.get("ObjectId"),
        "bus_stop_id": int(stop_id) if float(stop_id).is_integer() else stop_id,
        "location": attrs.get("location"),
        "direction": attrs.get("direction"),
        "route_number": attrs.get("route_number"),
        "route_name": attrs.get("route_name"),
        "has_benches": attrs.get("has_benches"),
        "has_trash_cans": attrs.get("has_trash_cans"),
        "has_shelters": attrs.get("has_shelters"),
        "lon": round(lon, 6) if lon is not None else None,
        "lat": round(lat, 6) if lat is not None else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Snapshot output path")
    parser.add_argument(
        "--layer-url",
        default=LAYER_URL,
        help="ArcGIS Feature Layer URL (layer id included)",
    )
    args = parser.parse_args(argv)

    retrieved_at = utc_now_iso()
    records = fetch_all_features(
        args.layer_url,
        out_fields=OUT_FIELDS,
        return_geometry=True,
        out_sr=4326,
        order_by_fields="ObjectId ASC",
        normalize=normalize,
        sort_key=lambda r: (r.get("bus_stop_id") is None, r.get("bus_stop_id") or 0),
    )
    envelope = snapshot_envelope(
        source_service_url=args.layer_url,
        records=records,
        retrieved_at=retrieved_at,
        extra={"dimension": "ddot_bus_stops"},
    )
    write_json_snapshot(str(args.out), envelope)
    print(f"Wrote {envelope['record_count']} bus stops → {args.out}", file=sys.stderr)
    print(f"source_service_url={args.layer_url}")
    print(f"retrieved_at={retrieved_at}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
