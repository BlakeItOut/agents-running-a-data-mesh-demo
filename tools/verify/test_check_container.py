#!/usr/bin/env python3
"""Behavior checks for the container conformance tool."""
from __future__ import annotations

import unittest

import check_container as cc


class ContainerCheckTest(unittest.TestCase):
    def test_structure_and_gap_table(self) -> None:
        errors, rows = cc.collect()
        self.assertEqual(errors, [])
        by_product: dict[str, dict[str, str]] = {}
        for product, element, status, _evidence in rows:
            by_product.setdefault(product, {})[element] = status

        live = by_product["Detroit Transit Live"]
        self.assertEqual(live["odps_manifest"], "pass")
        self.assertEqual(live["odcs_output_ports"], "pass")
        self.assertEqual(live["owner"], "pass")
        self.assertEqual(live["ports"], "pass")
        self.assertEqual(live["schema_registry"], "gap")
        self.assertEqual(live["terraform_module"], "gap")
        self.assertEqual(live["data_quality_rules"], "gap")
        self.assertEqual(live["streaming_agent"], "gap")
        self.assertEqual(live["lightning_tables"], "pass")
        lightning = next(
            evidence
            for product, element, _status, evidence in rows
            if product == "Detroit Transit Live" and element == "lightning_tables"
        )
        self.assertIn("confluent_rtce_topic", lightning)
        self.assertEqual(live["lineage"], "gap")

        self.assertTrue(all(status == "gap" for status in by_product["Open311"].values()))
        self.assertTrue(all(status == "gap" for status in by_product["Opportunity Scan inputs"].values()))
        ops = by_product["Ops events backbone"]
        self.assertEqual(ops["odps_manifest"], "pass")
        self.assertEqual(ops["odcs_output_ports"], "pass")
        self.assertEqual(ops["owner"], "pass")
        self.assertEqual(ops["schema_registry"], "gap")
        self.assertEqual(ops["ports"], "gap")
        self.assertEqual(ops["maturity"], "gap")


if __name__ == "__main__":
    unittest.main()
