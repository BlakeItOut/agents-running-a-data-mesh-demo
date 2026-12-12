#!/usr/bin/env python3
"""Emit one mesh.telemetry signal as JSON (stdlib only).

Always appends a JSON Lines envelope to a local log file. When
OTEL_EXPORTER_OTLP_ENDPOINT is set, also POSTs an OTLP/HTTP JSON span to
{endpoint}/v1/traces. No third-party dependencies — safe for GitHub Actions
without installing the OpenTelemetry SDK.

Examples:
  python3 tools/telemetry/emit.py \\
    --name verify-gate --status PASS --duration-ms 1234 \\
    --log-file artifacts/telemetry/telemetry.jsonl

  OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318 \\
  OTEL_SERVICE_NAME=verify-gate \\
  python3 tools/telemetry/emit.py --name verify-gate --status FAIL --duration-ms 50
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _hex_id(nbytes: int) -> str:
    return os.urandom(nbytes).hex()


def _service_name(cli_value: str | None) -> str:
    env = os.environ.get("OTEL_SERVICE_NAME", "").strip()
    if env:
        return env
    if cli_value:
        return cli_value
    return "mesh.telemetry"


def build_envelope(
    *,
    name: str,
    status: str,
    duration_ms: float,
    service: str,
    event_type: str = "trace.span",
    attributes: dict[str, Any] | None = None,
    trace_id: str | None = None,
    span_id: str | None = None,
    parent_span_id: str | None = None,
) -> dict[str, Any]:
    tid = trace_id or _hex_id(16)
    sid = span_id or _hex_id(8)
    return {
        "event_id": str(uuid.uuid4()),
        "event_ts": _utcnow_iso(),
        "event_type": event_type,
        "source": "mesh.telemetry",
        "service_name": service,
        "trace_id": tid,
        "span_id": sid,
        "parent_span_id": parent_span_id,
        "name": name,
        "status": status,
        "duration_ms": float(duration_ms),
        "attributes": attributes or {},
    }


def append_jsonl(path: Path, envelope: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(envelope, separators=(",", ":"), sort_keys=True))
        fh.write("\n")


def _otlp_endpoint() -> str | None:
    raw = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    return raw or None


def _traces_url(endpoint: str) -> str:
    base = endpoint.rstrip("/")
    if base.endswith("/v1/traces"):
        return base
    return f"{base}/v1/traces"


def export_otlp_http_span(envelope: dict[str, Any], *, timeout_seconds: float = 5.0) -> bool:
    """Best-effort OTLP/HTTP JSON export. Returns True on HTTP 2xx."""
    endpoint = _otlp_endpoint()
    if not endpoint:
        return False

    start_ns = int(time.time() * 1_000_000_000) - int(float(envelope["duration_ms"]) * 1_000_000)
    end_ns = start_ns + int(float(envelope["duration_ms"]) * 1_000_000)
    status_code = 2 if str(envelope.get("status", "")).upper() in {"FAIL", "ERROR", "FAILED"} else 1

    attrs = [
        {"key": "mesh.event_id", "value": {"stringValue": envelope["event_id"]}},
        {"key": "mesh.status", "value": {"stringValue": str(envelope.get("status") or "")}},
    ]
    for key, value in (envelope.get("attributes") or {}).items():
        if isinstance(value, bool):
            attrs.append({"key": str(key), "value": {"boolValue": value}})
        elif isinstance(value, int) and not isinstance(value, bool):
            attrs.append({"key": str(key), "value": {"intValue": str(value)}})
        elif isinstance(value, float):
            attrs.append({"key": str(key), "value": {"doubleValue": value}})
        else:
            attrs.append({"key": str(key), "value": {"stringValue": str(value)}})

    payload = {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {
                            "key": "service.name",
                            "value": {"stringValue": envelope["service_name"]},
                        }
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "tools.telemetry.emit", "version": "0.1.0"},
                        "spans": [
                            {
                                "traceId": envelope["trace_id"],
                                "spanId": envelope["span_id"],
                                "name": envelope["name"],
                                "kind": 1,
                                "startTimeUnixNano": str(start_ns),
                                "endTimeUnixNano": str(end_ns),
                                "attributes": attrs,
                                "status": {"code": status_code},
                            }
                        ],
                    }
                ],
            }
        ]
    }

    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        _traces_url(endpoint),
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "mesh-telemetry-emit/0.1",
        },
        method="POST",
    )
    headers_env = os.environ.get("OTEL_EXPORTER_OTLP_HEADERS", "").strip()
    if headers_env:
        for part in headers_env.split(","):
            if "=" not in part:
                continue
            key, value = part.split("=", 1)
            request.add_header(key.strip(), value.strip())

    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            code = getattr(response, "status", None) or response.getcode()
            return 200 <= int(code) < 300
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
        print(f"NOTICE: OTLP export skipped/failed: {exc}", file=sys.stderr)
        return False


def parse_attrs(items: list[str] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in items or []:
        if "=" not in item:
            raise SystemExit(f"attribute must be key=value, got {item!r}")
        key, value = item.split("=", 1)
        out[key] = value
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="Span / signal name")
    parser.add_argument("--status", default="ok", help="Outcome status (e.g. PASS, FAIL, ok)")
    parser.add_argument("--duration-ms", type=float, default=0.0, help="Duration in milliseconds")
    parser.add_argument(
        "--log-file",
        default="artifacts/telemetry/telemetry.jsonl",
        help="JSON Lines path to append",
    )
    parser.add_argument("--service", default=None, help="Override service name if OTEL_SERVICE_NAME unset")
    parser.add_argument("--event-type", default="trace.span", help="Envelope event_type")
    parser.add_argument("--attr", action="append", default=[], help="Extra attribute key=value")
    parser.add_argument("--trace-id", default=None, help="Optional 32-hex trace id")
    parser.add_argument("--span-id", default=None, help="Optional 16-hex span id")
    args = parser.parse_args(argv)

    service = _service_name(args.service)
    envelope = build_envelope(
        name=args.name,
        status=args.status,
        duration_ms=args.duration_ms,
        service=service,
        event_type=args.event_type,
        attributes=parse_attrs(args.attr),
        trace_id=args.trace_id,
        span_id=args.span_id,
    )

    log_path = Path(args.log_file)
    append_jsonl(log_path, envelope)
    print(f"PASS: appended telemetry event to {log_path}")

    if _otlp_endpoint():
        if export_otlp_http_span(envelope):
            print("PASS: OTLP/HTTP span exported")
        else:
            print("NOTICE: OTLP endpoint set but export did not succeed (local log still written)")
    else:
        print("NOTICE: OTEL_EXPORTER_OTLP_ENDPOINT unset — file-only emit (no-op export)")

    # Always succeed: telemetry must not fail the verify-gate.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
