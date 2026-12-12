"""Shared ArcGIS Feature Layer query helper with pagination.

stdlib-only. Used by the City of Detroit portal dimension loaders.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Iterator, Optional


DEFAULT_PAGE_SIZE = 2000
DEFAULT_TIMEOUT_SEC = 60
DEFAULT_RETRIES = 4
DEFAULT_BACKOFF_SEC = 1.5


class ArcGISQueryError(RuntimeError):
    """Raised when an ArcGIS query fails after retries or returns an error payload."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _request_json(url: str, timeout: float = DEFAULT_TIMEOUT_SEC) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "agents-running-a-data-mesh-demo/dimension-loaders",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        body = resp.read().decode(charset)
    payload = json.loads(body)
    if isinstance(payload, dict) and payload.get("error"):
        err = payload["error"]
        raise ArcGISQueryError(f"ArcGIS error {err.get('code')}: {err.get('message')} ({err.get('details')})")
    if not isinstance(payload, dict):
        raise ArcGISQueryError(f"Unexpected ArcGIS response type: {type(payload).__name__}")
    return payload


def query_page(
    layer_url: str,
    *,
    where: str = "1=1",
    out_fields: str = "*",
    return_geometry: bool = True,
    return_centroid: bool = False,
    out_sr: int = 4326,
    result_offset: Optional[int] = 0,
    result_record_count: int = DEFAULT_PAGE_SIZE,
    order_by_fields: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    retries: int = DEFAULT_RETRIES,
) -> dict[str, Any]:
    """Fetch one page from a Feature Layer `/query` endpoint."""
    base = layer_url.rstrip("/")
    if not base.endswith("/query"):
        base = f"{base}/query"

    params: dict[str, Any] = {
        "where": where,
        "outFields": out_fields,
        "returnGeometry": "true" if return_geometry else "false",
        "outSR": str(out_sr),
        "resultRecordCount": str(result_record_count),
        "f": "json",
    }
    if return_centroid:
        params["returnCentroid"] = "true"
    if result_offset is not None:
        params["resultOffset"] = str(result_offset)
    if order_by_fields:
        params["orderByFields"] = order_by_fields

    url = f"{base}?{urllib.parse.urlencode(params)}"
    last_err: Optional[BaseException] = None
    for attempt in range(retries + 1):
        try:
            return _request_json(url, timeout=timeout)
        except (urllib.error.URLError, TimeoutError, ArcGISQueryError, json.JSONDecodeError) as exc:
            last_err = exc
            if attempt >= retries:
                break
            time.sleep(DEFAULT_BACKOFF_SEC * (2**attempt))
    raise ArcGISQueryError(f"Failed querying {layer_url} where={where!r} offset={result_offset}: {last_err}")


def iter_features(
    layer_url: str,
    *,
    where: str = "1=1",
    out_fields: str = "*",
    return_geometry: bool = True,
    return_centroid: bool = False,
    out_sr: int = 4326,
    page_size: int = DEFAULT_PAGE_SIZE,
    order_by_fields: Optional[str] = None,
    object_id_field: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    retries: int = DEFAULT_RETRIES,
    progress: Optional[Callable[[int], None]] = None,
) -> Iterator[dict[str, Any]]:
    """Yield every feature from a layer, paging past `maxRecordCount`.

    When `object_id_field` is set, pages with `object_id_field > last_id`
    (preferred for large layers). Otherwise uses `resultOffset`.
    """
    if object_id_field:
        last_id = 0
        total = 0
        while True:
            page_where = f"({where}) AND ({object_id_field} > {last_id})"
            page = query_page(
                layer_url,
                where=page_where,
                out_fields=out_fields,
                return_geometry=return_geometry,
                return_centroid=return_centroid,
                out_sr=out_sr,
                result_offset=None,
                result_record_count=page_size,
                order_by_fields=f"{object_id_field} ASC",
                timeout=timeout,
                retries=retries,
            )
            features = page.get("features") or []
            if not features:
                break
            for feature in features:
                yield feature
                attrs = feature.get("attributes") or {}
                oid = attrs.get(object_id_field)
                if oid is not None:
                    last_id = max(last_id, int(oid))
            total += len(features)
            if progress:
                progress(total)
            if len(features) < page_size and not page.get("exceededTransferLimit"):
                break
            if len(features) < page_size:
                break
        return

    offset = 0
    total = 0
    while True:
        page = query_page(
            layer_url,
            where=where,
            out_fields=out_fields,
            return_geometry=return_geometry,
            return_centroid=return_centroid,
            out_sr=out_sr,
            result_offset=offset,
            result_record_count=page_size,
            order_by_fields=order_by_fields,
            timeout=timeout,
            retries=retries,
        )
        features = page.get("features") or []
        if not features:
            break
        for feature in features:
            yield feature
        total += len(features)
        if progress:
            progress(total)
        if not page.get("exceededTransferLimit"):
            break
        offset += len(features)


def fetch_all_features(
    layer_url: str,
    *,
    where: str = "1=1",
    out_fields: str = "*",
    return_geometry: bool = True,
    return_centroid: bool = False,
    out_sr: int = 4326,
    page_size: int = DEFAULT_PAGE_SIZE,
    order_by_fields: Optional[str] = None,
    object_id_field: Optional[str] = None,
    normalize: Optional[Callable[[dict[str, Any]], Optional[dict[str, Any]]]] = None,
    sort_key: Optional[Callable[[dict[str, Any]], Any]] = None,
    progress: Optional[Callable[[int], None]] = None,
) -> list[dict[str, Any]]:
    """Pull all pages and optionally normalize + sort for idempotent snapshots."""
    records: list[dict[str, Any]] = []
    for feature in iter_features(
        layer_url,
        where=where,
        out_fields=out_fields,
        return_geometry=return_geometry,
        return_centroid=return_centroid,
        out_sr=out_sr,
        page_size=page_size,
        order_by_fields=order_by_fields,
        object_id_field=object_id_field,
        progress=progress,
    ):
        if normalize is None:
            records.append(feature)
            continue
        row = normalize(feature)
        if row is not None:
            records.append(row)
    if sort_key is not None:
        records.sort(key=sort_key)
    return records


def point_xy(geometry: Optional[dict[str, Any]]) -> tuple[Optional[float], Optional[float]]:
    if not geometry:
        return None, None
    if "x" in geometry and "y" in geometry:
        return float(geometry["x"]), float(geometry["y"])
    return None, None


def polygon_centroid(geometry: Optional[dict[str, Any]]) -> tuple[Optional[float], Optional[float]]:
    """Simple ring-average centroid (adequate for small urban parcels)."""
    if not geometry:
        return None, None
    rings = geometry.get("rings") or []
    if not rings:
        return None, None
    pts = rings[0]
    if not pts:
        return None, None
    xs = [float(p[0]) for p in pts]
    ys = [float(p[1]) for p in pts]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def snapshot_envelope(
    *,
    source_service_url: str,
    records: Iterable[dict[str, Any]],
    retrieved_at: Optional[str] = None,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    rows = list(records)
    envelope: dict[str, Any] = {
        "source_service_url": source_service_url,
        "retrieved_at": retrieved_at or utc_now_iso(),
        "record_count": len(rows),
        "records": rows,
    }
    if extra:
        envelope.update(extra)
    return envelope


def write_json_snapshot(path: str, envelope: dict[str, Any], *, gzip_compress: bool = False) -> None:
    import gzip
    from pathlib import Path

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(envelope, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    if gzip_compress or str(out).endswith(".gz"):
        with gzip.open(out, "wt", encoding="utf-8") as fh:
            fh.write(payload)
    else:
        out.write_text(payload, encoding="utf-8")
