#!/usr/bin/env python3
"""Load Detroit Educational Institutions (Primary and Secondary Schools).

Idempotent: overwrites data/dimensions/schools.json with a normalized snapshot
sorted by CEPI entity_code. Each record carries the CEPI EEM entity code.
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

# City of Detroit Open Data — Primary and Secondary Schools (Detroit Educational Institutions)
LAYER_URL = (
    "https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services/"
    "Primary_and_Secondary_Schools/FeatureServer/0"
)

OUT_FIELDS = (
    "OBJECTID,ENTITY_ID,ENTITY_CODE,ENTITY_NAME,ADDRESS,ZIP_CODE,GRADE_LEVELS,"
    "ENTITY_TYPE,ENTITY_TYPE_GROUP,ENTITY_TYPE_CATEGORY,ENTITY_STATUS,"
    "LOCAL_SCHOOL_DISTRICT,PARCEL_ID"
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO_ROOT / "data" / "dimensions" / "schools.json"


def normalize(feature: dict) -> dict | None:
    attrs = feature.get("attributes") or {}
    lon, lat = point_xy(feature.get("geometry"))
    entity_code = attrs.get("ENTITY_CODE")
    if entity_code is None or str(entity_code).strip() == "":
        return None
    return {
        "object_id": attrs.get("OBJECTID"),
        "entity_code": str(entity_code).strip(),  # CEPI EEM entity code
        "entity_id": attrs.get("ENTITY_ID"),  # MDE agreement number
        "entity_name": (attrs.get("ENTITY_NAME") or "").strip() or attrs.get("ENTITY_NAME"),
        "address": (attrs.get("ADDRESS") or "").strip() or None,
        "zip_code": attrs.get("ZIP_CODE"),
        "grade_levels": attrs.get("GRADE_LEVELS"),
        "entity_type": attrs.get("ENTITY_TYPE"),
        "entity_type_group": attrs.get("ENTITY_TYPE_GROUP"),
        "entity_type_category": attrs.get("ENTITY_TYPE_CATEGORY"),
        "entity_status": attrs.get("ENTITY_STATUS"),
        "local_school_district": attrs.get("LOCAL_SCHOOL_DISTRICT"),
        "parcel_id": attrs.get("PARCEL_ID"),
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
        order_by_fields="OBJECTID ASC",
        normalize=normalize,
        sort_key=lambda r: (r.get("entity_code") or "", r.get("object_id") or 0),
    )
    envelope = snapshot_envelope(
        source_service_url=args.layer_url,
        records=records,
        retrieved_at=retrieved_at,
        extra={"dimension": "schools", "cepi_entity_code_field": "entity_code"},
    )
    write_json_snapshot(str(args.out), envelope)
    print(f"Wrote {envelope['record_count']} schools → {args.out}", file=sys.stderr)
    print(f"source_service_url={args.layer_url}")
    print(f"retrieved_at={retrieved_at}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
