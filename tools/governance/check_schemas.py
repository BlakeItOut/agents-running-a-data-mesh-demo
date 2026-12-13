#!/usr/bin/env python3
"""Validate committed payload fixtures against the registry JSON Schemas.

Exits 0 when every register=true JSON schema accepts its fixture. Avro subjects
adopted from Schema Registry are checked only for file presence.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft7Validator, Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "schemas" / "registry"
TOPICS = json.loads((REGISTRY / "topics.json").read_text(encoding="utf-8"))

FIXTURES = {
    "schemas/registry/raw-vehicle-positions.schema.json": "raw-vehicle-positions.json",
    "schemas/registry/service-alerts.schema.json": "service-alerts.json",
    "schemas/registry/gtfs-routes.schema.json": "gtfs-routes.json",
    "schemas/registry/gtfs-stops.schema.json": "gtfs-stops.json",
    "schemas/registry/data-products.schema.json": "data-products.json",
    "schemas/registry/open311-requests.schema.json": "open311-requests.json",
    "data-products/build-events/schemas/event-envelope.schema.json": "ops-events.json",
    "schemas/registry/insight-input.schema.json": "insight-input.json",
    "schemas/registry/insights.schema.json": "insights.json",
}


def _validator(schema: dict):
    draft = schema.get("$schema", "")
    if "2020-12" in draft:
        return Draft202012Validator(schema)
    return Draft7Validator(schema)


def main() -> int:
    failed = 0
    seen_tags = set(TOPICS["tags"])
    for entry in TOPICS["topics"]:
        for tag in entry.get("tags") or []:
            if tag not in seen_tags:
                print(f"FAIL: unknown tag {tag} on {entry['topic']}")
                failed += 1
        if not entry.get("register"):
            continue
        path = ROOT / entry["schema_file"]
        if not path.is_file():
            print(f"FAIL: missing schema file {entry['schema_file']}")
            failed += 1
            continue
        if entry.get("format") == "AVRO":
            print(f"PASS: avro file present {entry['schema_file']}")
            continue
        schema = json.loads(path.read_text(encoding="utf-8"))
        fixture_name = FIXTURES.get(entry["schema_file"])
        if not fixture_name:
            print(f"FAIL: no fixture mapped for {entry['schema_file']}")
            failed += 1
            continue
        fixture = json.loads((REGISTRY / "fixtures" / fixture_name).read_text(encoding="utf-8"))
        errors = sorted(_validator(schema).iter_errors(fixture), key=lambda e: list(e.path))
        if errors:
            failed += 1
            print(f"FAIL: {entry['topic']} fixture does not match {entry['schema_file']}")
            for err in errors:
                print(f"  {list(err.path)}: {err.message}")
        else:
            print(f"PASS: {entry['topic']} fixture matches {entry['schema_file']}")

    # Open311 is intentionally unregistered. Still check the schema against its fixture.
    open311_schema = json.loads(
        (REGISTRY / "open311-requests.schema.json").read_text(encoding="utf-8")
    )
    open311 = json.loads(
        (REGISTRY / "fixtures" / "open311-requests.json").read_text(encoding="utf-8")
    )
    errors = list(_validator(open311_schema).iter_errors(open311))
    if errors:
        failed += 1
        print("FAIL: open311 fixture")
        for err in errors:
            print(f"  {list(err.path)}: {err.message}")
    else:
        print("PASS: open311 schema matches fixture (not registered; topic absent)")

    if failed:
        print(f"FAIL: {failed} schema check(s)")
        return 1
    print("PASS: registry JSON Schemas match fixtures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
