#!/usr/bin/env python3
"""Check sampled live payloads (from maturity_readback.py) against declared contracts.

Offline: reads an evidence directory, never touches Confluent. References:
  - flink/sql/02a (raw typed view JSON paths), 01a/01b (dim columns + format),
    02b/03 (enriched columns + declared value.format)
  - data-products/build-events ODCS + event-envelope.schema.json (ops events)
  - optional draft ODCS for enriched positions (PR #34, not on main) via --draft-enriched-odcs

Writes <evidence>/conformance.json and prints a summary.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / "flink" / "sql"


def load_samples(ev: Path, topic: str) -> list[dict]:
    p = ev / "samples" / f"{topic}.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]


def null_rates(rows: list[dict], fields: list[str]) -> dict[str, dict]:
    out = {}
    for f in fields:
        missing = sum(1 for r in rows if f not in r)
        null = sum(1 for r in rows if f in r and r[f] is None)
        out[f] = {"absent": missing, "null": null, "present_non_null": len(rows) - missing - null}
    return out


def sql_columns(sql_text: str) -> list[tuple[str, str]]:
    cols = []
    for m in re.finditer(r"^\s*`(\w+)`\s+([A-Z_]+(?:\(\d+\))?)", sql_text, re.M):
        cols.append((m.group(1), m.group(2)))
    return cols


def sql_value_format(sql_text: str) -> str | None:
    m = re.search(r"'value\.format'\s*=\s*'([^']+)'", sql_text)
    return m.group(1) if m else None


class AvroReader:
    def __init__(self, data: bytes):
        self.b, self.i = data, 0

    def long(self) -> int:
        shift = result = 0
        while True:
            byte = self.b[self.i]
            self.i += 1
            result |= (byte & 0x7F) << shift
            if not byte & 0x80:
                break
            shift += 7
        return (result >> 1) ^ -(result & 1)

    def bytes_(self) -> bytes:
        n = self.long()
        v = self.b[self.i:self.i + n]
        self.i += n
        return v

    def double(self) -> float:
        v = struct.unpack("<d", self.b[self.i:self.i + 8])[0]
        self.i += 8
        return v


def decode_nullable_avro(data: bytes, cols: list[tuple[str, str]]) -> dict[str, Any]:
    """Decode a record whose fields are all ["null", T] unions, in DDL order."""
    r = AvroReader(data)
    out: dict[str, Any] = {}
    for name, typ in cols:
        idx = r.long()
        if idx == 0:
            out[name] = None
            continue
        if idx != 1:
            raise ValueError(f"unexpected union index {idx} at {name}")
        if typ in ("STRING",):
            out[name] = r.bytes_().decode("utf-8")
        elif typ == "BYTES":
            out[name] = r.bytes_().decode("utf-8", errors="replace")
        elif typ == "DOUBLE":
            out[name] = r.double()
        else:  # BIGINT, TIMESTAMP_LTZ(3)
            out[name] = r.long()
    if r.i != len(data):
        raise ValueError(f"trailing bytes: consumed {r.i} of {len(data)}")
    return out


def check_raw(ev: Path) -> dict:
    rows_raw = load_samples(ev, "detroit.transit.raw.vehicle_positions")
    rows = [r["value"].get("json") or {} for r in rows_raw]
    paths = re.findall(r"'\$\.(\w+)'", (SQL / "02a_create_raw_vehicle_positions.sql").read_text())
    rates = null_rates(rows, paths)
    return {
        "reference": "flink/sql/02a_create_raw_vehicle_positions.sql JSON paths (no ODCS exists)",
        "samples": len(rows),
        "sr_framed": sum(1 for r in rows_raw if "sr_schema_id" in r["value"]),
        "encodings": sorted({r["value"].get("encoding") for r in rows_raw}),
        "field_rates": rates,
        "fields_never_populated": [f for f, v in rates.items() if rows and v["present_non_null"] == 0],
    }


def check_enriched(ev: Path, draft_odcs: Path | None) -> dict:
    rows_raw = load_samples(ev, "detroit.transit.enriched.vehicle_positions")
    ddl_02b = (SQL / "02b_create_enriched_vehicle_positions.sql").read_text()
    cols = [c for c in sql_columns((SQL / "03_enrich_vehicle_positions.sql").read_text().split(") AS")[0])]
    decoded, errors = [], []
    for r in rows_raw:
        v = r["value"]
        if v.get("encoding") != "binary" or "b64" not in v:
            errors.append(f"offset {r['offset']}: encoding={v.get('encoding')} (no full binary body)")
            continue
        try:
            decoded.append(decode_nullable_avro(base64.b64decode(v["b64"]), cols))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"offset {r['offset']}: {exc}")
    rates = null_rates(decoded, [c for c, _ in cols])
    res: dict[str, Any] = {
        "reference": "flink/sql/02b (declared format) + 03 (materialized columns); no ODCS on main",
        "samples": len(rows_raw),
        "declared_value_format_02b": sql_value_format(ddl_02b),
        "observed_encodings": sorted({r["value"].get("encoding") for r in rows_raw}),
        "sr_schema_ids": sorted({r["value"].get("sr_schema_id") for r in rows_raw if r["value"].get("sr_schema_id")}),
        "kafka_key_null": sum(1 for r in rows_raw if r["key"].get("encoding") == "null"),
        "avro_decoded_ok": len(decoded),
        "avro_decode_errors": errors[:10],
        "field_rates": rates,
        "fields_never_populated": [f for f, v in rates.items() if decoded and v["present_non_null"] == 0],
        "route_join_hit_rate": (sum(1 for d in decoded if d.get("route_long_name")) / len(decoded)) if decoded else None,
        "stop_join_hit_rate": (sum(1 for d in decoded if d.get("stop_name")) / len(decoded)) if decoded else None,
        "example_decoded": decoded[0] if decoded else None,
    }
    if draft_odcs and draft_odcs.exists():
        doc = yaml.safe_load(draft_odcs.read_text())
        obj = doc["schema"][0]
        req = [p["name"] for p in obj.get("properties", []) if p.get("required")]
        res["draft_odcs_pr34"] = {
            "physicalName": obj.get("physicalName"),
            "matches_live_topic": obj.get("physicalName") == "detroit.transit.enriched.vehicle_positions",
            "required_fields": req,
            "required_absent_from_live_schema": [f for f in req if f not in dict(cols)],
            "required_null_in_samples": {f: rates[f]["null"] for f in req if f in rates and rates[f]["null"]},
        }
    return res


def check_dims(ev: Path) -> dict:
    out = {}
    for topic, sql in (("detroit.transit.dim.gtfs_routes", "01a_create_dim_gtfs_routes.sql"),
                       ("detroit.transit.dim.gtfs_stops", "01b_create_dim_gtfs_stops.sql")):
        text = (SQL / sql).read_text()
        rows_raw = load_samples(ev, topic)
        rows = [r["value"].get("json") or {} for r in rows_raw]
        fields = [c for c, _ in sql_columns(text) if c != "key"]
        out[topic] = {
            "reference": f"flink/sql/{sql}",
            "samples": len(rows),
            "declared_value_format": sql_value_format(text),
            "sr_framed": sum(1 for r in rows_raw if "sr_schema_id" in r["value"]),
            "encodings": sorted({r["value"].get("encoding") for r in rows_raw}),
            "fields_absent_in_any_sample": sorted({f for f in fields for r in rows if f not in r}),
        }
    return out


def check_ops(ev: Path) -> dict:
    from jsonschema import Draft202012Validator

    schema = json.loads((ROOT / "data-products/build-events/schemas/event-envelope.schema.json").read_text())
    odcs = yaml.safe_load((ROOT / "data-products/build-events/build-events.odcs.yaml").read_text())
    req = [p["name"] for p in odcs["schema"][0]["properties"] if p.get("required")]
    validator = Draft202012Validator(schema)
    rows_raw = load_samples(ev, "detroit.transit.ops.events")
    results = []
    for r in rows_raw:
        doc = r["value"].get("json")
        errs = [e.message[:200] for e in validator.iter_errors(doc)] if isinstance(doc, dict) else ["not JSON"]
        missing = [f for f in req if not isinstance(doc, dict) or doc.get(f) in (None, "")]
        results.append({"offset": r["offset"], "partition": r["partition"],
                        "type": (doc or {}).get("type"), "schema_errors": errs, "odcs_required_missing": missing})
    return {"reference": "build-events.odcs.yaml + schemas/event-envelope.schema.json",
            "samples": len(rows_raw), "conforming": sum(1 for x in results if not x["schema_errors"] and not x["odcs_required_missing"]),
            "results": results}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("evidence", type=Path)
    ap.add_argument("--draft-enriched-odcs", type=Path, default=None)
    args = ap.parse_args(argv)
    report = {
        "raw.vehicle_positions": check_raw(args.evidence),
        "enriched.vehicle_positions": check_enriched(args.evidence, args.draft_enriched_odcs),
        "dims": check_dims(args.evidence),
        "ops.events": check_ops(args.evidence),
    }
    (args.evidence / "conformance.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
