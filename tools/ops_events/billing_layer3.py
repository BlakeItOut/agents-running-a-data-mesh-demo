#!/usr/bin/env python3
"""Layer 3 — polled Confluent Costs API + Metrics proxy; emit drift on material delta.

Costs: GET https://api.confluent.cloud/billing/v1/costs (daily; up to 72h lag).
Metrics: near-real-time consumption proxy — never invoice truth.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
sys.path.insert(0, str(ROOT / "tools" / "ops_events"))

import ops_events as oe  # noqa: E402
from emit import _maybe_publish_kafka  # noqa: E402

COSTS_URL = "https://api.confluent.cloud/billing/v1/costs"
METRICS_QUERY_URL = "https://api.telemetry.confluent.cloud/v2/metrics/cloud/query"
DEFAULT_DRIFT_THRESHOLD = 0.20


def _basic_auth(key: str, secret: str) -> str:
    token = base64.b64encode(f"{key}:{secret}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def _http_json(url: str, *, auth: str, method: str = "GET", body: dict | None = None) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": auth,
            "Content-Type": "application/json",
            "User-Agent": "detroit-transit-ops-events-billing/0.2",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            code = getattr(resp, "status", None) or resp.getcode()
            return int(code), json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8")[:500]
        except Exception:  # noqa: BLE001
            detail = str(exc)
        return int(exc.code), {"error": detail}
    except urllib.error.URLError as exc:
        return 0, {"error": str(exc)}


def fetch_costs(auth: str, start: date, end: date) -> tuple[bool, float, dict[str, Any]]:
    """Return (ok, total_amount_usd, meta). end is exclusive per Confluent docs."""
    qs = urllib.parse.urlencode(
        {"start_date": start.isoformat(), "end_date": end.isoformat(), "page_size": 5000}
    )
    code, payload = _http_json(f"{COSTS_URL}?{qs}", auth=auth)
    if code != 200 or not isinstance(payload, dict) or "data" not in payload:
        return False, 0.0, {"http_status": code, "body": payload}
    total = 0.0
    rows = 0
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        amt = item.get("amount")
        if amt is None:
            amt = item.get("original_amount")
        try:
            total += float(amt or 0)
            rows += 1
        except (TypeError, ValueError):
            continue
    return True, total, {"http_status": code, "row_count": rows, "start": start.isoformat(), "end": end.isoformat()}


def fetch_metrics_proxy(auth: str) -> tuple[bool, dict[str, Any]]:
    """Best-effort Metrics API probe — records availability, not a full bill."""
    # Minimal probe: if the endpoint rejects auth/body we still document proxy status.
    body = {
        "aggregations": [{"metric": "io.confluent.kafka.server/received_bytes"}],
        "granularity": "PT1H",
        "intervals": [],
    }
    code, payload = _http_json(METRICS_QUERY_URL, auth=auth, method="POST", body=body)
    ok = code in {200, 400}  # 400 often means bad interval — endpoint reachable
    return ok, {"http_status": code, "reachable": ok, "note": "metrics are a spend proxy, not invoice truth", "body_keys": list(payload)[:8] if isinstance(payload, dict) else []}


def material_drift(a: float, b: float, threshold: float) -> tuple[bool, float]:
    ref = max(abs(a), abs(b), 1e-9)
    pct = abs(a - b) / ref
    return pct >= threshold, pct


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "BlakeItOut/agents-running-a-data-mesh-demo"))
    p.add_argument("--actor", default=os.environ.get("GITHUB_ACTOR") or "ops-events-billing")
    p.add_argument("--log-file", default="artifacts/ops-events/ops-events.jsonl")
    p.add_argument("--ledger-remaining-usd", type=float, default=None, help="BUDGET.md remaining for drift compare")
    p.add_argument("--drift-threshold", type=float, default=DEFAULT_DRIFT_THRESHOLD)
    p.add_argument("--no-kafka", action="store_true")
    p.add_argument("--allow-derived-fallback", action="store_true", help="If Costs API fails, emit derived snapshot from ledger")
    args = p.parse_args(argv)

    key = os.environ.get("CONFLUENT_CLOUD_API_KEY", "").strip()
    secret = os.environ.get("CONFLUENT_CLOUD_API_SECRET", "").strip()
    log_path = Path(args.log_file)
    emitted = 0

    if not key or not secret:
        print("NOTICE: CONFLUENT_CLOUD_API_KEY/SECRET unset — Layer 3 Costs/Metrics skipped", file=sys.stderr)
        if args.allow_derived_fallback and args.ledger_remaining_usd is not None:
            burned = oe.BUDGET_ENVELOPE_USD - float(args.ledger_remaining_usd)
            event = oe.make_event(
                "billing.confluent.spend_snapshot",
                repo=args.repo,
                actor=args.actor,
                source="billing.layer3.derived-fallback",
                payload={
                    "burned_usd": burned,
                    "remaining_usd": args.ledger_remaining_usd,
                    "sourcing": "derived",
                    "layer": 3,
                    "delivery": "polled",
                    "staleness_note": "ledger-derived fallback; Costs API credentials absent",
                },
            )
            oe.append_event_jsonl(log_path, event)
            print(oe.event_json_line(event))
            emitted += 1
            if oe.budget_threshold_crossed(burned_usd=burned):
                thr = oe.make_event(
                    "billing.budget.threshold_crossed",
                    repo=args.repo,
                    actor=args.actor,
                    source="billing.layer3.threshold",
                    payload={
                        "burned_usd": burned,
                        "remaining_usd": args.ledger_remaining_usd,
                        "threshold_usd": oe.BUDGET_THRESHOLD_USD,
                        "threshold_pct": oe.BUDGET_THRESHOLD_PCT,
                        "sourcing": "derived",
                        "layer": 3,
                        "delivery": "polled",
                        "gardener": "budget",
                    },
                )
                oe.append_event_jsonl(log_path, thr)
                print(oe.event_json_line(thr))
                emitted += 1
        print(f"PASS: layer3 emitted={emitted} (no API creds)")
        return 0

    auth = _basic_auth(key, secret)
    # Prefer complete days: end exclusive = today-2 (≈72h lag guidance).
    end = date.today() - timedelta(days=2)
    start = end - timedelta(days=5)
    if start >= end:
        end = date.today()
        start = end - timedelta(days=1)

    ok, total, meta = fetch_costs(auth, start, end)
    metrics_ok, metrics_meta = fetch_metrics_proxy(auth)

    if ok:
        event = oe.make_event(
            "billing.confluent.spend_snapshot",
            repo=args.repo,
            actor=args.actor,
            source="billing.layer3.costs-api",
            payload={
                "costs_amount_usd": total,
                "sourcing": "api",
                "layer": 3,
                "delivery": "polled",
                "staleness_note": "Costs API daily aggregation; documented lag up to 72 hours",
                "costs_window": meta,
                "metrics_proxy": metrics_meta,
                "metrics_proxy_note": "near-real-time consumption proxy — not invoice truth",
            },
            event_id=f"confluent-costs-{meta.get('start')}-{meta.get('end')}-{round(total, 4)}",
        )
        oe.append_event_jsonl(log_path, event)
        print(f"PASS: layer3 spend_snapshot costs_amount_usd={total}")
        print(oe.event_json_line(event))
        if not args.no_kafka:
            print(f"NOTICE: kafka={_maybe_publish_kafka(event)}")
        emitted += 1

        if args.ledger_remaining_usd is not None:
            ledger_burned = oe.BUDGET_ENVELOPE_USD - float(args.ledger_remaining_usd)
            drifted, pct = material_drift(total, ledger_burned, args.drift_threshold)
            if drifted:
                drift = oe.make_event(
                    "dataquality.billing_drift_detected",
                    repo=args.repo,
                    actor=args.actor,
                    source="billing.layer3.reconcile",
                    payload={
                        "figure_a": total,
                        "figure_a_label": "confluent_costs_api_usd",
                        "figure_b": ledger_burned,
                        "figure_b_label": "budget_ledger_burned_usd",
                        "drift_pct": round(pct, 4),
                        "sourcing": "derived",
                        "layer": 3,
                        "delivery": "polled",
                        "verdict": "fail",
                        "gardener": "budget",
                        "staleness_note": "Costs may lag 72h; ledger may lead or lag apply timing",
                    },
                )
                oe.append_event_jsonl(log_path, drift)
                print(f"PASS: billing_drift_detected drift_pct={pct:.2%}")
                print(oe.event_json_line(drift))
                if not args.no_kafka:
                    print(f"NOTICE: kafka={_maybe_publish_kafka(drift)}")
                emitted += 1

            if oe.budget_threshold_crossed(burned_usd=max(total, ledger_burned)):
                thr = oe.make_event(
                    "billing.budget.threshold_crossed",
                    repo=args.repo,
                    actor=args.actor,
                    source="billing.layer3.threshold",
                    payload={
                        "burned_usd": max(total, ledger_burned),
                        "remaining_usd": args.ledger_remaining_usd,
                        "threshold_usd": oe.BUDGET_THRESHOLD_USD,
                        "threshold_pct": oe.BUDGET_THRESHOLD_PCT,
                        "sourcing": "derived",
                        "layer": 3,
                        "delivery": "polled",
                        "gardener": "budget",
                    },
                )
                oe.append_event_jsonl(log_path, thr)
                print(oe.event_json_line(thr))
                emitted += 1
    else:
        print(
            f"NOTICE: Costs API unavailable (status={meta.get('http_status')}); "
            "not fabricating amounts. Needs OrganizationAdmin or BillingAdmin.",
            file=sys.stderr,
        )
        print(json.dumps({"metrics_proxy": metrics_meta, "costs_meta": meta}))

    print(f"PASS: layer3 emitted={emitted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
