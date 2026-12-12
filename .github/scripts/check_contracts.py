#!/usr/bin/env python3
"""Validate data-products ODPS/ODCS YAML and maturity evidence for verify-gate."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml
from jsonschema import Draft201909Validator

ROOT = Path("data-products")
ODPS_SCHEMA = Path(".bitol-schemas/odps-json-schema-v1.1.0.json")
ODCS_SCHEMA = Path(".bitol-schemas/odcs-json-schema-v3.2.0.json")
LEVELS = {"M0": 0, "M1": 1, "M2": 2, "M3": 3, "M4": 4}


def load_yaml(path: Path) -> dict:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, dict) else {}


def find_files(patterns: tuple[str, ...]) -> list[Path]:
    files: list[Path] = []
    for pat in patterns:
        files.extend(ROOT.rglob(pat))
    return sorted({p for p in files if p.is_file()})


def custom_prop(doc: dict, name: str):
    for item in doc.get("customProperties") or []:
        if isinstance(item, dict) and item.get("property") == name:
            return item.get("value")
    return None


def claimed_maturity(doc: dict) -> str | None:
    raw = custom_prop(doc, "maturity")
    if raw is None:
        return None
    value = str(raw).strip().upper()
    if re.fullmatch(r"M[0-4]", value):
        return value
    return str(raw)


def schema_errors(validator: Draft201909Validator, doc: dict) -> list[str]:
    errs = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
    out = []
    for e in errs[:10]:
        loc = ".".join(str(x) for x in e.path) or "(root)"
        out.append(f"{loc}: {e.message}")
    return out


def has_ownership(odcs: dict) -> bool:
    team = odcs.get("team")
    if isinstance(team, dict) and (team.get("members") or team.get("name")):
        return True
    if isinstance(team, list) and team:
        return True
    return False


def has_schema(odcs: dict) -> bool:
    schema = odcs.get("schema")
    return isinstance(schema, list) and len(schema) > 0


def has_quality(odcs: dict) -> bool:
    schema = odcs.get("schema") or []
    if not isinstance(schema, list):
        return False
    for obj in schema:
        if not isinstance(obj, dict):
            continue
        if obj.get("quality"):
            return True
        for prop in obj.get("properties") or []:
            if isinstance(prop, dict) and prop.get("quality"):
                return True
    return False


def has_sla(odcs: dict) -> bool:
    sla = odcs.get("slaProperties")
    return isinstance(sla, list) and len(sla) > 0


def resolve_contract(contract_id: str, by_id: dict[str, tuple[Path, dict]]) -> tuple[Path, dict] | None:
    return by_id.get(contract_id)


def main() -> int:
    if not ROOT.is_dir():
        print("NOTICE: data-products/ absent — skipping ODPS/ODCS validation")
        return 0

    odps_files = find_files(("*.odps.yaml", "*.odps.yml"))
    odcs_files = find_files(("*.odcs.yaml", "*.odcs.yml"))
    if not odps_files and not odcs_files:
        print("NOTICE: no ODPS/ODCS YAML under data-products/ — skipping")
        return 0

    odps_v = Draft201909Validator(json.loads(ODPS_SCHEMA.read_text()))
    odcs_v = Draft201909Validator(json.loads(ODCS_SCHEMA.read_text()))

    failed = 0
    odcs_by_id: dict[str, tuple[Path, dict]] = {}
    odps_docs: list[tuple[Path, dict]] = []

    for path in odcs_files:
        doc = load_yaml(path)
        errs = schema_errors(odcs_v, doc)
        if errs:
            failed += 1
            print(f"FAIL ODCS: {path}")
            for e in errs:
                print(f"  - {e}")
        else:
            print(f"PASS ODCS: {path}")
        cid = doc.get("id")
        if isinstance(cid, str) and cid:
            odcs_by_id[cid] = (path, doc)

    product_maturity: dict[str, str] = {}

    for path in odps_files:
        doc = load_yaml(path)
        odps_docs.append((path, doc))
        errs = schema_errors(odps_v, doc)
        if errs:
            failed += 1
            print(f"FAIL ODPS: {path}")
            for e in errs:
                print(f"  - {e}")
            continue
        print(f"PASS ODPS: {path}")

        level = claimed_maturity(doc)
        pid = doc.get("id")
        if isinstance(pid, str) and level in LEVELS:
            product_maturity[pid] = level

        if level is None:
            print(f"NOTICE: {path} has no customProperties.maturity (treated as M0)")
            continue
        if level not in LEVELS:
            failed += 1
            print(f"FAIL maturity: {path} claims invalid maturity {level!r}")
            continue

        n = LEVELS[level]
        before = failed

        if n >= 2:
            ports = doc.get("outputPorts") or []
            if not ports:
                failed += 1
                print(f"FAIL M2: {path} claims {level} but has no outputPorts")
            for port in ports:
                if not isinstance(port, dict):
                    continue
                pname = port.get("name") or "(unnamed)"
                cid = port.get("contractId")
                if not cid:
                    failed += 1
                    print(f"FAIL M2: {path} output port {pname!r} missing contractId")
                    continue
                resolved = resolve_contract(str(cid), odcs_by_id)
                if not resolved:
                    failed += 1
                    print(f"FAIL M2: {path} output port {pname!r} contractId {cid!r} not found")
                    continue
                cpath, cdoc = resolved
                if schema_errors(odcs_v, cdoc):
                    failed += 1
                    print(f"FAIL M2: {cpath} for port {pname!r} does not validate")
                if not has_schema(cdoc):
                    failed += 1
                    print(f"FAIL M2: {cpath} for port {pname!r} missing schema")
                if not has_ownership(cdoc):
                    failed += 1
                    print(f"FAIL M2: {cpath} for port {pname!r} missing ownership (team)")

        if n >= 3:
            for port in doc.get("outputPorts") or []:
                if not isinstance(port, dict):
                    continue
                cid = port.get("contractId")
                resolved = resolve_contract(str(cid), odcs_by_id) if cid else None
                if not resolved:
                    continue
                cpath, cdoc = resolved
                if not has_quality(cdoc):
                    failed += 1
                    print(
                        f"FAIL M3: {cpath} for port {port.get('name')!r} "
                        "missing data-quality section"
                    )

        if n >= 4:
            for port in doc.get("outputPorts") or []:
                if not isinstance(port, dict):
                    continue
                cid = port.get("contractId")
                resolved = resolve_contract(str(cid), odcs_by_id) if cid else None
                if not resolved:
                    continue
                cpath, cdoc = resolved
                if not has_sla(cdoc):
                    failed += 1
                    print(
                        f"FAIL M4: {cpath} for port {port.get('name')!r} "
                        "missing slaProperties"
                    )

        if failed == before:
            print(f"PASS maturity evidence: {path} claims {level}")

    # Composite rule: input ports only on products at M3+.
    for path, doc in odps_docs:
        for port in doc.get("inputPorts") or []:
            if not isinstance(port, dict):
                continue
            cid = port.get("contractId")
            if not cid:
                continue
            resolved = resolve_contract(str(cid), odcs_by_id)
            if not resolved:
                continue
            _, cdoc = resolved
            source_product = cdoc.get("dataProduct")
            if not isinstance(source_product, str):
                continue
            src_level = product_maturity.get(source_product)
            if src_level is None:
                continue
            if LEVELS[src_level] < 3:
                failed += 1
                print(
                    f"FAIL composite: {path} input port {port.get('name')!r} "
                    f"binds {source_product} at {src_level} (need M3+)"
                )

    if failed:
        print(f"FAIL: {failed} contract/maturity check(s) failed")
        return 1
    print("PASS: ODPS/ODCS and maturity evidence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
