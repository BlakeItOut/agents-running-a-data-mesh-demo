#!/usr/bin/env python3
"""Serve the Opportunity Scan UI and the live /api/snapshot JSON."""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.scan.dimensions import get_dimensions  # noqa: E402
from ui.scan.gtfsrt import enrich_vehicles, get_vehicles  # noqa: E402
from ui.scan.maturity import resolve_products  # noqa: E402
from ui.scan.score import Levers  # noqa: E402
from ui.scan.snapshot import build_snapshot  # noqa: E402

UI_DIR = Path(__file__).resolve().parent
STATIC = {
    "/": UI_DIR / "index.html",
    "/index.html": UI_DIR / "index.html",
    "/styles.css": UI_DIR / "styles.css",
    "/js/app.js": UI_DIR / "js" / "app.js",
}
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
}


def _one(query: dict[str, list[str]], name: str, default: str = "") -> str:
    values = query.get(name)
    if not values:
        return default
    return values[0]


def _float(query: dict[str, list[str]], name: str, default: float) -> float:
    raw = _one(query, name, "")
    if raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _int(query: dict[str, list[str]], name: str, default: int) -> int:
    raw = _one(query, name, "")
    if raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def snapshot_from_query(query: dict[str, list[str]]) -> dict:
    levers = Levers(
        radius_m=_int(query, "radius_m", 400),
        land_bank_weight=_float(query, "land_bank_weight", 1.0),
        vacant_weight=_float(query, "vacant_weight", 0.15),
        transit_weight=_float(query, "transit_weight", 2.0),
        transit_mode=_one(query, "transit_mode", "served") or "served",
    )
    force = _one(query, "fresh", "") in {"1", "true", "yes"}
    dimensions = get_dimensions(ROOT)
    vehicles, meta, error = get_vehicles(force=force)
    enriched = enrich_vehicles(vehicles, dimensions.routes_by_id, dimensions.gtfs_stops_by_id)
    return build_snapshot(
        repo_root=ROOT,
        dimensions=dimensions,
        vehicles=enriched,
        vehicle_meta=meta,
        vehicle_error=error,
        levers=levers,
        prompt=_one(query, "prompt", ""),
        products=resolve_products(ROOT),
    )


class Handler(BaseHTTPRequestHandler):
    server_version = "OpportunityScan/1.0"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/snapshot":
            self._snapshot(parse_qs(parsed.query))
            return
        if parsed.path == "/health":
            self._send(200, b'{"ok":true}\n', "application/json")
            return
        path = STATIC.get(parsed.path)
        if path is None or not path.is_file():
            self._send(404, b"Not found\n", "text/plain; charset=utf-8")
            return
        self._send(200, path.read_bytes(), CONTENT_TYPES.get(path.suffix, "application/octet-stream"))

    def _snapshot(self, query: dict[str, list[str]]) -> None:
        try:
            payload = snapshot_from_query(query)
        except Exception as exc:
            traceback.print_exc()
            body = json.dumps({"error": f"{type(exc).__name__}: {exc}"}).encode("utf-8")
            self._send(500, body, "application/json")
            return
        body = json.dumps(payload).encode("utf-8")
        self._send(200, body, "application/json")


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", "8080"))
    started = time.perf_counter()
    print("Loading Detroit dimension snapshots...", flush=True)
    dimensions = get_dimensions(ROOT)
    schools = len(dimensions.schools)
    stops = len(dimensions.stops)
    elapsed = time.perf_counter() - started
    print(
        f"Dimensions ready in {elapsed:.1f}s. schools={schools} stops={stops}",
        flush=True,
    )
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Detroit Opportunity Scan UI → http://127.0.0.1:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
