#!/usr/bin/env python3
"""Validate ODPS / ODCS YAML against Bitol published JSON Schemas."""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

import yaml
from jsonschema import Draft201909Validator

ODPS_SCHEMA_URL = (
    "https://raw.githubusercontent.com/bitol-io/open-data-product-standard/"
    "main/schema/odps-json-schema-v1.1.0.json"
)
ODCS_SCHEMA_URL = (
    "https://raw.githubusercontent.com/bitol-io/open-data-contract-standard/"
    "main/schema/odcs-json-schema-v3.2.0.json"
)


def find_manifests(root: Path) -> tuple[list[Path], list[Path]]:
    odps: list[Path] = []
    odcs: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        name = path.name.lower()
        if name.endswith(".odps.yaml") or name.endswith(".odps.yml"):
            odps.append(path)
        elif name.endswith(".odcs.yaml") or name.endswith(".odcs.yml"):
            odcs.append(path)
    return odps, odcs


def load_schema(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.load(resp)


def validate(files: list[Path], schema: dict, label: str) -> int:
    errors = 0
    validator = Draft201909Validator(schema)
    for path in files:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        errs = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
        if errs:
            errors += 1
            print(f"FAIL {label}: {path}")
            for e in errs[:10]:
                loc = ".".join(str(x) for x in e.path) or "(root)"
                print(f"  - {loc}: {e.message}")
        else:
            print(f"PASS {label}: {path}")
    return errors


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    odps_files, odcs_files = find_manifests(root)
    if not odps_files and not odcs_files:
        print("SKIP: no *.odps.yaml / *.odcs.yaml manifests in the repo yet")
        return 0

    failed = 0
    if odps_files:
        failed += validate(odps_files, load_schema(ODPS_SCHEMA_URL), "ODPS")
    if odcs_files:
        failed += validate(odcs_files, load_schema(ODCS_SCHEMA_URL), "ODCS")

    if failed:
        print(f"FAIL: {failed} manifest(s) invalid against Bitol schemas")
        return 1
    print("PASS: ODPS/ODCS manifests valid against Bitol schemas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
