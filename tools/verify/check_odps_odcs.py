#!/usr/bin/env python3
"""Validate ODPS / ODCS YAML against Bitol published JSON Schemas."""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

import yaml
from jsonschema import Draft201909Validator

# Pin to commit SHAs (not branch tips). Filenames carry the Bitol version;
# the SHA freezes the bytes so `main` edits cannot silently change the gate.
ODPS_SCHEMA_COMMIT = "04995037fc003ead1da27f65a40a09eb0664b591"
ODCS_SCHEMA_COMMIT = "c1708cd791e339e882675e427332998f1d67860f"
ODPS_SCHEMA_URL = (
    "https://raw.githubusercontent.com/bitol-io/open-data-product-standard/"
    f"{ODPS_SCHEMA_COMMIT}/schema/odps-json-schema-v1.1.0.json"
)
ODCS_SCHEMA_URL = (
    "https://raw.githubusercontent.com/bitol-io/open-data-contract-standard/"
    f"{ODCS_SCHEMA_COMMIT}/schema/odcs-json-schema-v3.2.0.json"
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


def validate(files: list[Path], schema: dict, label: str) -> tuple[int, dict[Path, object]]:
    errors = 0
    docs: dict[Path, object] = {}
    validator = Draft201909Validator(schema)
    for path in files:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        docs[path] = doc
        errs = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
        if errs:
            errors += 1
            print(f"FAIL {label}: {path}")
            for e in errs[:10]:
                loc = ".".join(str(x) for x in e.path) or "(root)"
                print(f"  - {loc}: {e.message}")
        else:
            print(f"PASS {label}: {path}")
    return errors, docs


def check_port_contract_bindings(
    odps_docs: dict[Path, object], odcs_docs: dict[Path, object]
) -> int:
    """STEERING: every product port that names a contract must resolve to an ODCS id.

    Bitol's schema leaves contractId optional; this repo's gate does not.
    Output ports must declare contractId, and that id must match an ODCS
    manifest `id` in the tree. Unresolved or missing bindings fail loudly.
    """
    odcs_ids: dict[str, Path] = {}
    dup_errors = 0
    for path, doc in odcs_docs.items():
        if not isinstance(doc, dict):
            continue
        cid = doc.get("id")
        if not isinstance(cid, str) or not cid:
            print(f"FAIL ODCS binding: {path} has no string id")
            dup_errors += 1
            continue
        if cid in odcs_ids:
            print(
                f"FAIL ODCS binding: duplicate contract id {cid} in "
                f"{odcs_ids[cid]} and {path}"
            )
            dup_errors += 1
            continue
        odcs_ids[cid] = path

    bind_errors = 0
    for path, doc in odps_docs.items():
        if not isinstance(doc, dict):
            continue
        ports = doc.get("outputPorts") or []
        if not isinstance(ports, list):
            print(f"FAIL ODPS binding: {path} outputPorts is not a list")
            bind_errors += 1
            continue
        if not ports:
            # Minimal schema-valid products can omit ports; STEERING still
            # requires contracts on ports when a product is more than a stub.
            # Fail closed: an ODPS without output ports cannot claim a product.
            print(f"FAIL ODPS binding: {path} has no outputPorts")
            bind_errors += 1
            continue
        for i, port in enumerate(ports):
            if not isinstance(port, dict):
                print(f"FAIL ODPS binding: {path} outputPorts[{i}] is not an object")
                bind_errors += 1
                continue
            name = port.get("name", f"#{i}")
            cid = port.get("contractId")
            if not isinstance(cid, str) or not cid:
                print(
                    f"FAIL ODPS binding: {path} outputPorts[{name}] "
                    f"missing contractId"
                )
                bind_errors += 1
                continue
            if cid not in odcs_ids:
                print(
                    f"FAIL ODPS binding: {path} outputPorts[{name}] "
                    f"contractId={cid} does not match any *.odcs.yaml id"
                )
                bind_errors += 1
            else:
                print(
                    f"PASS ODPS binding: {path} outputPorts[{name}] -> "
                    f"{odcs_ids[cid]}"
                )
    return dup_errors + bind_errors


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    odps_files, odcs_files = find_manifests(root)
    if not odps_files and not odcs_files:
        print("SKIP: no *.odps.yaml / *.odcs.yaml manifests in the repo yet")
        return 0

    failed = 0
    odps_docs: dict[Path, object] = {}
    odcs_docs: dict[Path, object] = {}
    if odps_files:
        print(f"ODPS schema pin: {ODPS_SCHEMA_COMMIT}")
        n, odps_docs = validate(odps_files, load_schema(ODPS_SCHEMA_URL), "ODPS")
        failed += n
    if odcs_files:
        print(f"ODCS schema pin: {ODCS_SCHEMA_COMMIT}")
        n, odcs_docs = validate(odcs_files, load_schema(ODCS_SCHEMA_URL), "ODCS")
        failed += n

    # Only enforce bindings when Bitol schema validation succeeded for both
    # sides we care about; still run binding checks on docs that parsed.
    if failed == 0 and odps_files:
        failed += check_port_contract_bindings(odps_docs, odcs_docs)

    if failed:
        print(f"FAIL: {failed} ODPS/ODCS check(s) failed")
        return 1
    print("PASS: ODPS/ODCS manifests valid against Bitol schemas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
