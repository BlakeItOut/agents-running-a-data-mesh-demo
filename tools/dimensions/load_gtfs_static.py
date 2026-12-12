#!/usr/bin/env python3
"""Load DDOT static GTFS routes.txt / stops.txt into dimension snapshots.

Prefers the Mobility Database mirrored ZIP (mdb-464) because the canonical
detroitmi.gov URL is often Cloudflare-blocked from datacenter IPs
(see DATA_SOURCES.md / RISK.md). Writes:

  data/dimensions/gtfs_routes.json
  data/dimensions/gtfs_stops.json

stdlib only — no extra pip packages.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from arcgis import snapshot_envelope, utc_now_iso, write_json_snapshot

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROUTES_OUT = REPO_ROOT / "data" / "dimensions" / "gtfs_routes.json"
DEFAULT_STOPS_OUT = REPO_ROOT / "data" / "dimensions" / "gtfs_stops.json"

# Mobility Database stable "latest" mirror for DDOT schedule (mdb-464)
MDB_LATEST_URL = (
    "https://storage.googleapis.com/storage/v1/b/mdb-latest/o/"
    "us-michigan-detroit-department-of-transportation-ddot-gtfs-464.zip?alt=media"
)
CANONICAL_PRODUCER_URL = (
    "https://www.detroitmi.gov/Portals/0/docs/deptoftransportation/pdfs/ddot_gtfs.zip"
)

USER_AGENT = "agents-running-a-data-mesh-demo/gtfs-static-loader"


def _download(url: str, timeout: float = 120.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"Accept": "*/*", "User-Agent": USER_AGENT},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _read_csv_from_zip(zf: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    # GTFS zips sometimes nest files; match basename.
    member = None
    for info in zf.infolist():
        if info.is_dir():
            continue
        if Path(info.filename).name.lower() == name.lower():
            member = info.filename
            break
    if member is None:
        raise FileNotFoundError(f"{name} not found in GTFS zip")
    raw = zf.read(member)
    text = raw.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def normalize_route(row: dict[str, str]) -> dict[str, Any] | None:
    route_id = (row.get("route_id") or "").strip()
    if not route_id:
        return None
    return {
        "route_id": route_id,
        "agency_id": (row.get("agency_id") or "").strip() or None,
        "route_short_name": (row.get("route_short_name") or "").strip() or None,
        "route_long_name": (row.get("route_long_name") or "").strip() or None,
        "route_desc": (row.get("route_desc") or "").strip() or None,
        "route_type": int(row["route_type"]) if (row.get("route_type") or "").strip().isdigit() else None,
        "route_url": (row.get("route_url") or "").strip() or None,
        "route_color": (row.get("route_color") or "").strip() or None,
        "route_text_color": (row.get("route_text_color") or "").strip() or None,
    }


def normalize_stop(row: dict[str, str]) -> dict[str, Any] | None:
    stop_id = (row.get("stop_id") or "").strip()
    if not stop_id:
        return None
    lat_raw = (row.get("stop_lat") or "").strip()
    lon_raw = (row.get("stop_lon") or "").strip()
    try:
        stop_lat = float(lat_raw) if lat_raw else None
    except ValueError:
        stop_lat = None
    try:
        stop_lon = float(lon_raw) if lon_raw else None
    except ValueError:
        stop_lon = None
    return {
        "stop_id": stop_id,
        "stop_code": (row.get("stop_code") or "").strip() or None,
        "stop_name": (row.get("stop_name") or "").strip() or None,
        "stop_desc": (row.get("stop_desc") or "").strip() or None,
        "stop_lat": stop_lat,
        "stop_lon": stop_lon,
        "location_type": (row.get("location_type") or "").strip() or None,
        "parent_station": (row.get("parent_station") or "").strip() or None,
        "wheelchair_boarding": (row.get("wheelchair_boarding") or "").strip() or None,
    }


def load_from_zip_bytes(blob: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        route_rows = _read_csv_from_zip(zf, "routes.txt")
        stop_rows = _read_csv_from_zip(zf, "stops.txt")
    routes_out = [rec for row in route_rows if (rec := normalize_route(row))]
    stops_out = [rec for row in stop_rows if (rec := normalize_stop(row))]
    routes_out.sort(key=lambda r: r["route_id"])
    stops_out.sort(key=lambda r: r["stop_id"])
    return routes_out, stops_out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default=MDB_LATEST_URL,
        help="GTFS ZIP URL (default: Mobility Database mdb-464 latest mirror)",
    )
    parser.add_argument("--routes-out", type=Path, default=DEFAULT_ROUTES_OUT)
    parser.add_argument("--stops-out", type=Path, default=DEFAULT_STOPS_OUT)
    parser.add_argument(
        "--zip-path",
        type=Path,
        default=None,
        help="Use a local GTFS ZIP instead of downloading",
    )
    args = parser.parse_args(argv)

    retrieved_at = utc_now_iso()
    source_url = str(args.zip_path) if args.zip_path else args.url

    try:
        if args.zip_path:
            blob = args.zip_path.read_bytes()
        else:
            blob = _download(args.url)
    except (urllib.error.URLError, OSError) as exc:
        print(f"ERROR: failed to fetch GTFS zip from {source_url}: {exc}", file=sys.stderr)
        print(
            f"Fallback tip: download {CANONICAL_PRODUCER_URL} (or the MDB mirror) locally "
            "and re-run with --zip-path.",
            file=sys.stderr,
        )
        return 1

    routes, stops = load_from_zip_bytes(blob)
    if not routes or not stops:
        print("ERROR: empty routes or stops after parse", file=sys.stderr)
        return 1

    routes_env = snapshot_envelope(
        source_service_url=source_url,
        records=routes,
        retrieved_at=retrieved_at,
        extra={
            "dimension": "ddot_gtfs_routes",
            "producer_url": CANONICAL_PRODUCER_URL,
            "mdb_source_id": 464,
        },
    )
    stops_env = snapshot_envelope(
        source_service_url=source_url,
        records=stops,
        retrieved_at=retrieved_at,
        extra={
            "dimension": "ddot_gtfs_stops",
            "producer_url": CANONICAL_PRODUCER_URL,
            "mdb_source_id": 464,
        },
    )
    write_json_snapshot(str(args.routes_out), routes_env)
    write_json_snapshot(str(args.stops_out), stops_env)

    print(f"Wrote {routes_env['record_count']} routes → {args.routes_out}", file=sys.stderr)
    print(f"Wrote {stops_env['record_count']} stops → {args.stops_out}", file=sys.stderr)
    print(f"source_service_url={source_url}")
    print(f"retrieved_at={retrieved_at}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
