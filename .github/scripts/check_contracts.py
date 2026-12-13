#!/usr/bin/env python3
"""Check maturity evidence on ODPS products for the verify gate.

Bitol schema validation stays in tools/verify/check_odps_odcs.py.
This script enforces MATURITY.md for a claimed customProperties.maturity:

- M2+: every output port resolves to an ODCS with schema and team ownership
- M3+: that ODCS has a data-quality section
- M4: that ODCS has slaProperties
- composites: an input port may bind only a product claimed at M3 or higher

Live flow, feed liveness, and Confluent lineage for M3+ are cycle evidence
in CYCLELOG.md. This script does not call Confluent.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

LEVELS = {"M0": 0, "M1": 1, "M2": 2, "M3": 3, "M4": 4}
ODPS_GLOBS = ("*.odps.yaml", "*.odps.yml")
ODCS_GLOBS = ("*.odcs.yaml", "*.odcs.yml")


def load_yaml(path: Path) -> dict:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, dict) else {}


def find_files(root: Path, patterns: tuple[str, ...]) -> list[Path]:
    files: list[Path] = []
    for pat in patterns:
        files.extend(root.rglob(pat))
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
    return str(raw).strip().upper()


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


def evaluate(root: Path) -> tuple[list[str], int]:
    """Return log lines and a failure count. Zero failures is a pass."""
    lines: list[str] = []
    if not root.is_dir():
        lines.append("SKIP: data-products/ absent, maturity evidence not checked")
        return lines, 0

    odps_files = find_files(root, ODPS_GLOBS)
    odcs_files = find_files(root, ODCS_GLOBS)
    if not odps_files and not odcs_files:
        lines.append("SKIP: no ODPS/ODCS YAML under data-products/, maturity evidence not checked")
        return lines, 0

    failed = 0
    odcs_by_id: dict[str, tuple[Path, dict]] = {}
    for path in odcs_files:
        doc = load_yaml(path)
        cid = doc.get("id")
        if isinstance(cid, str) and cid:
            odcs_by_id[cid] = (path, doc)

    product_maturity: dict[str, str] = {}
    odps_docs: list[tuple[Path, dict]] = []

    for path in odps_files:
        doc = load_yaml(path)
        odps_docs.append((path, doc))
        level = claimed_maturity(doc)
        pid = doc.get("id")
        if isinstance(pid, str) and level in LEVELS:
            product_maturity[pid] = level

        if level is None:
            lines.append(f"NOTICE: {path} has no customProperties.maturity (treated as M0)")
            continue
        if level not in LEVELS:
            failed += 1
            lines.append(f"FAIL maturity: {path} claims invalid maturity {level!r}")
            continue

        n = LEVELS[level]
        before = failed

        if n >= 2:
            ports = doc.get("outputPorts") or []
            if not ports:
                failed += 1
                lines.append(f"FAIL M2: {path} claims {level} but has no outputPorts")
            for port in ports:
                if not isinstance(port, dict):
                    continue
                pname = port.get("name") or "(unnamed)"
                cid = port.get("contractId")
                if not cid:
                    failed += 1
                    lines.append(f"FAIL M2: {path} output port {pname!r} missing contractId")
                    continue
                resolved = odcs_by_id.get(str(cid))
                if not resolved:
                    failed += 1
                    lines.append(
                        f"FAIL M2: {path} output port {pname!r} contractId {cid!r} not found"
                    )
                    continue
                cpath, cdoc = resolved
                if not has_schema(cdoc):
                    failed += 1
                    lines.append(f"FAIL M2: {cpath} for port {pname!r} missing schema")
                if not has_ownership(cdoc):
                    failed += 1
                    lines.append(
                        f"FAIL M2: {cpath} for port {pname!r} missing ownership (team)"
                    )

        if n >= 3:
            for port in doc.get("outputPorts") or []:
                if not isinstance(port, dict):
                    continue
                cid = port.get("contractId")
                resolved = odcs_by_id.get(str(cid)) if cid else None
                if not resolved:
                    continue
                cpath, cdoc = resolved
                if not has_quality(cdoc):
                    failed += 1
                    lines.append(
                        f"FAIL M3: {cpath} for port {port.get('name')!r} "
                        "missing data-quality section"
                    )

        if n >= 4:
            for port in doc.get("outputPorts") or []:
                if not isinstance(port, dict):
                    continue
                cid = port.get("contractId")
                resolved = odcs_by_id.get(str(cid)) if cid else None
                if not resolved:
                    continue
                cpath, cdoc = resolved
                if not has_sla(cdoc):
                    failed += 1
                    lines.append(
                        f"FAIL M4: {cpath} for port {port.get('name')!r} missing slaProperties"
                    )

        if failed == before:
            lines.append(f"PASS maturity evidence: {path} claims {level}")

    for path, doc in odps_docs:
        for port in doc.get("inputPorts") or []:
            if not isinstance(port, dict):
                continue
            cid = port.get("contractId")
            if not cid:
                continue
            resolved = odcs_by_id.get(str(cid))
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
                lines.append(
                    f"FAIL composite: {path} input port {port.get('name')!r} "
                    f"binds {source_product} at {src_level} (need M3+)"
                )

    if failed:
        lines.append(f"FAIL: {failed} maturity evidence check(s) failed")
    else:
        lines.append("PASS: maturity evidence")
    return lines, failed


def run(root: Path) -> int:
    lines, failed = evaluate(root)
    for line in lines:
        print(line)
    return 1 if failed else 0


def main() -> int:
    return run(Path("data-products"))


if __name__ == "__main__":
    sys.exit(main())
