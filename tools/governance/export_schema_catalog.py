#!/usr/bin/env python3
"""Write SCHEMA_CATALOG.md from schemas/registry/topics.json.

Agents read that file instead of calling Schema Registry for topic semantics.
Pass --live path/to/subjects.json to fill schema ids from a readback.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOPICS_PATH = ROOT / "schemas" / "registry" / "topics.json"
OUT = ROOT / "SCHEMA_CATALOG.md"


def _live_index(path: Path | None) -> dict[str, dict]:
    if path is None or not path.is_file():
        return {}
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {row["subject"]: row for row in doc.get("subjects") or []}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=Path, default=None)
    args = parser.parse_args(argv)
    doc = json.loads(TOPICS_PATH.read_text(encoding="utf-8"))
    live = _live_index(args.live)

    lines = [
        "# Schema catalog",
        "",
        "Local export of every Detroit mesh topic, its Schema Registry subject, and the semantics agents need. Read this file before calling Schema Registry.",
        "",
        "Source of truth for registration is `schemas/registry/topics.json` plus the schema files it names. Terraform (`terraform/schemas.tf`) registers `register: true` subjects at BACKWARD compatibility. Refresh this page with:",
        "",
        "```bash",
        "python3 tools/governance/export_schema_catalog.py",
        "```",
        "",
        "After a live readback, pass `--live artifacts/schema-registry/subjects.json` so schema ids are filled in.",
        "",
        "Broker schema validation (`confluent.value.schema.validation`) is not available on Standard cluster `lkc-81owqp7`. The config key is absent, an incremental alter does not stick, and plain JSON produces succeed. Confluent's cluster matrix lists schema validation as Dedicated-only. Do not set the key. Producers for raw positions, alerts, dimensions, and ops events write plain JSON, so validation would reject them even on a Dedicated cluster.",
        "",
        "## Gap at audit (2026-12-13, before this registration)",
        "",
        "Cluster `lkc-81owqp7`, environment `env-n9y8kv` (`detroit-transit-mesh`).",
        "",
        "| topic | schema at audit | format | compatibility |",
        "| --- | --- | --- | --- |",
    ]
    for entry in doc["topics"]:
        lines.append(
            f"| `{entry['topic']}` | {entry.get('audit_schema') or 'NONE'} | {entry.get('audit_format') or ''} | {entry.get('compatibility') or '—'} |"
        )

    lines += [
        "",
        "`detroit.civic.open311.requests` was named in the governance directive and is not on the cluster. The poller name `detroit.civic.raw.open311_requests` is not on the cluster either. The Open311 JSON Schema is in the repo and is not registered.",
        "",
        "## Subjects",
        "",
    ]
    for entry in doc["topics"]:
        lines.append(f"### `{entry['topic']}`")
        lines.append("")
        lines.append(entry.get("purpose") or "")
        lines.append("")
        subject = entry.get("subject") or "(none)"
        live_row = live.get(entry.get("subject") or "")
        schema_id = live_row.get("id") if live_row else "not in this export"
        version = live_row.get("version") if live_row else "—"
        compat = (live_row or {}).get("compatibility") or entry.get("compatibility") or "—"
        lines.append(f"- Subject: `{subject}`")
        lines.append(f"- Register: `{str(entry.get('register')).lower()}`")
        lines.append(f"- Format: `{entry.get('format') or '—'}`")
        lines.append(f"- Compatibility: `{compat}`")
        lines.append(f"- Schema id: `{schema_id}` version `{version}`")
        lines.append(f"- Schema file: `{entry.get('schema_file') or '—'}`")
        lines.append(f"- Contract: {entry.get('contract_ref') or '—'}")
        lines.append(
            f"- Product: {entry.get('product_name') or '—'} / domain `{entry.get('domain') or '—'}` / owner {entry.get('owner') or '—'}"
        )
        tags = ", ".join(f"`{tag}`" for tag in entry.get("tags") or []) or "—"
        lines.append(f"- Tags: {tags}")
        lines.append(f"- Produce validation: {entry.get('validation')}")
        lines.append("")

    lines += [
        "## How agents should use this",
        "",
        "1. Start here, not at the Schema Registry API. The schema file linked above is the document to parse.",
        "2. Treat BACKWARD as the compatibility mode. Add optional fields in a new version. Do not rename or remove a field a producer already writes.",
        "3. Raw GTFS-RT, alerts, dimensions, and ops events are plain JSON. Enriched positions are Avro with a schema id in the Confluent wire header when Flink wrote them. Insight topics are JSON with that same wire header. Do not decode those values as UTF-8 until the first five bytes are stripped.",
        "4. The PR #34 enriched ODCS (`vehicle-positions-enriched`, contract `3a9f1c22-8d4e-4b7a-9c01-5e6f7a8b9c0d`) is a draft for a placeholder topic and an Avro shape (`event_id`, `event_ts`, `geohash`). The live enriched topic is `detroit.transit.enriched.vehicle_positions` and its bytes are Flink Avro. Use the registered schema, and keep `agency_id` when you project a new version.",
        "5. Flink internal topics whose names start with `detroit_transit_` and end in `_typed` are not mesh ports. Do not register a subject for them.",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
