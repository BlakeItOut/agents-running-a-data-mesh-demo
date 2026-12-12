#!/usr/bin/env python3
"""Load current-tax-year Detroit parcels as the spatial spine.

Idempotent: overwrites data/dimensions/parcels.json.gz with a normalized
snapshot sorted by parcel_number. Polygon geometry is reduced to a
centroid (lon/lat) so the snapshot stays git-friendly; taxpayer PII fields
are omitted.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from arcgis import (
    iter_features,
    point_xy,
    snapshot_envelope,
    utc_now_iso,
    write_json_snapshot,
)

# City of Detroit Open Data — Parcels (Current) / current tax year spatial spine
LAYER_URL = (
    "https://services2.arcgis.com/qvkbeam7Wirps6zC/ArcGIS/rest/services/"
    "Parcels_Current/FeatureServer/0"
)

OUT_FIELDS = (
    "object_id,parcel_number,address,council_district,zip_code,"
    "property_class,property_class_desc,tax_status,tax_status_description,"
    "assessed_value,taxable_value,total_square_footage,zoning"
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO_ROOT / "data" / "dimensions" / "parcels.json.gz"


def normalize(feature: dict) -> dict | None:
    attrs = feature.get("attributes") or {}
    parcel_number = attrs.get("parcel_number")
    if parcel_number is None or str(parcel_number).strip() == "":
        return None
    # Prefer server-side centroid (returnCentroid=true); fall back to point geom.
    lon, lat = point_xy(feature.get("centroid") or feature.get("geometry"))
    return {
        "object_id": attrs.get("object_id"),
        "parcel_number": str(parcel_number).strip(),
        "address": attrs.get("address"),
        "council_district": attrs.get("council_district"),
        "zip_code": attrs.get("zip_code"),
        "property_class": attrs.get("property_class"),
        "property_class_desc": attrs.get("property_class_desc"),
        "tax_status": attrs.get("tax_status"),
        "tax_status_description": attrs.get("tax_status_description"),
        "assessed_value": attrs.get("assessed_value"),
        "taxable_value": attrs.get("taxable_value"),
        "total_square_footage": attrs.get("total_square_footage"),
        "zoning": attrs.get("zoning"),
        "lon": round(lon, 6) if lon is not None else None,
        "lat": round(lat, 6) if lat is not None else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Snapshot output path (.json.gz)")
    parser.add_argument(
        "--layer-url",
        default=LAYER_URL,
        help="ArcGIS Feature Layer URL (layer id included)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional cap on records (for smoke tests); omit for full layer",
    )
    args = parser.parse_args(argv)

    retrieved_at = utc_now_iso()
    limit = args.limit

    def _progress(n: int) -> None:
        if n % 20000 == 0 or n <= 2000:
            print(f"... fetched {n} features", file=sys.stderr)

    records: list[dict] = []
    for feature in iter_features(
        args.layer_url,
        out_fields=OUT_FIELDS,
        return_geometry=False,
        return_centroid=True,
        out_sr=4326,
        object_id_field="object_id",
        progress=_progress,
    ):
        row = normalize(feature)
        if row is None:
            continue
        records.append(row)
        if limit is not None and len(records) >= limit:
            break

    records.sort(key=lambda r: (r.get("parcel_number") or "", r.get("object_id") or 0))
    envelope = snapshot_envelope(
        source_service_url=args.layer_url,
        records=records,
        retrieved_at=retrieved_at,
        extra={
            "dimension": "parcels_current",
            "geometry_representation": "server_centroid_wgs84",
            "note": "Current-tax-year parcels spatial spine; full rings omitted in favor of centroids.",
        },
    )
    write_json_snapshot(str(args.out), envelope, gzip_compress=True)
    print(f"Wrote {envelope['record_count']} parcels → {args.out}", file=sys.stderr)
    print(f"source_service_url={args.layer_url}")
    print(f"retrieved_at={retrieved_at}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
