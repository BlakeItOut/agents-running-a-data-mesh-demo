#!/usr/bin/env python3
"""Maturity evidence checks. No network."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import yaml

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import check_contracts as cc  # noqa: E402


def _write(root: Path, rel: str, doc: dict) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")


def _odcs(
    cid: str,
    *,
    schema: bool = True,
    team: bool = True,
    quality: bool = False,
    sla: bool = False,
    data_product: str | None = None,
) -> dict:
    doc: dict = {"apiVersion": "v3.0.2", "kind": "DataContract", "id": cid}
    if data_product:
        doc["dataProduct"] = data_product
    if schema:
        obj: dict = {"name": "Event", "properties": [{"name": "id"}]}
        if quality:
            obj["quality"] = [{"type": "library", "dimension": "completeness"}]
        doc["schema"] = [obj]
    if team:
        doc["team"] = {"name": "Owners"}
    if sla:
        doc["slaProperties"] = [{"property": "latency", "value": 60, "unit": "s"}]
    return doc


def _odps(
    pid: str,
    level: str | None,
    *,
    contract: str | None = "c1",
    inputs: str | None = None,
) -> dict:
    doc: dict = {
        "apiVersion": "v1.1.0",
        "kind": "DataProduct",
        "id": pid,
        "name": "Example",
        "version": "0.1.0",
        "status": "draft",
    }
    if level is not None:
        doc["customProperties"] = [{"property": "maturity", "value": level}]
    if contract is not None:
        doc["outputPorts"] = [{"name": "out", "contractId": contract}]
    if inputs is not None:
        doc["inputPorts"] = [{"name": "in", "contractId": inputs}]
    return doc


class TestMaturityEvidence(unittest.TestCase):
    def test_absent_root_skips(self) -> None:
        lines, failed = cc.evaluate(Path("/tmp/does-not-exist-maturity-root"))
        self.assertEqual(failed, 0)
        self.assertTrue(any(line.startswith("SKIP:") for line in lines))

    def test_m2_with_schema_and_team_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "p.odps.yaml", _odps("p1", "M2"))
            _write(root, "c.odcs.yaml", _odcs("c1"))
            lines, failed = cc.evaluate(root)
        self.assertEqual(failed, 0, lines)
        self.assertTrue(any("PASS maturity evidence" in line and "M2" in line for line in lines))

    def test_m2_missing_team_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "p.odps.yaml", _odps("p1", "M2"))
            _write(root, "c.odcs.yaml", _odcs("c1", team=False))
            _lines, failed = cc.evaluate(root)
        self.assertGreater(failed, 0)

    def test_invalid_level_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "p.odps.yaml", _odps("p1", "M9", contract=None))
            lines, failed = cc.evaluate(root)
        self.assertEqual(failed, 1)
        self.assertTrue(any("invalid maturity" in line for line in lines))

    def test_m3_requires_quality(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "p.odps.yaml", _odps("p1", "M3"))
            _write(root, "c.odcs.yaml", _odcs("c1", quality=False))
            _lines, failed = cc.evaluate(root)
        self.assertGreater(failed, 0)

    def test_m3_with_quality_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "p.odps.yaml", _odps("p1", "M3"))
            _write(root, "c.odcs.yaml", _odcs("c1", quality=True))
            lines, failed = cc.evaluate(root)
        self.assertEqual(failed, 0, lines)

    def test_m4_requires_sla(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "p.odps.yaml", _odps("p1", "M4"))
            _write(root, "c.odcs.yaml", _odcs("c1", quality=True, sla=False))
            _lines, failed = cc.evaluate(root)
        self.assertGreater(failed, 0)

    def test_composite_rejects_m2_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "src.odps.yaml", _odps("src", "M2", contract="csrc"))
            _write(root, "src.odcs.yaml", _odcs("csrc"))
            _write(root, "cmp.odps.yaml", _odps("cmp", "M3", contract="ccmp", inputs="cin"))
            _write(root, "cin.odcs.yaml", _odcs("cin", quality=True, data_product="src"))
            _write(root, "ccmp.odcs.yaml", _odcs("ccmp", quality=True))
            lines, failed = cc.evaluate(root)
        self.assertGreater(failed, 0)
        self.assertTrue(any(line.startswith("FAIL composite:") for line in lines))

    def test_missing_maturity_is_m0_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "p.odps.yaml", _odps("p1", None, contract="c1"))
            _write(root, "c.odcs.yaml", _odcs("c1"))
            lines, failed = cc.evaluate(root)
        self.assertEqual(failed, 0, lines)
        self.assertTrue(any("treated as M0" in line for line in lines))


if __name__ == "__main__":
    unittest.main()
