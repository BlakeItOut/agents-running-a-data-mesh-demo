#!/usr/bin/env python3
"""Checks for the staged teardown: redacted destroy set, plan gate, cost math, workflow order."""

from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from datetime import timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.teardown.cost_accounting import (  # noqa: E402
    ADVANCED_SINCE,
    ALLOCATION,
    AS_OF,
    CLUSTER_FIRST_STATE,
    CCU_RATE,
    DEADLINE,
    ECKU_RATE,
    ENVELOPE,
    GOVERNANCE_RATE,
    RTCE_CREATED,
    figures,
    render_markdown,
)
from tools.teardown.plan_gate import assess  # noqa: E402
from tools.teardown.require_aws_for_state import managed_aws_addresses  # noqa: E402
from tools.teardown.redact_plan_text import redact  # noqa: E402
from tools.teardown.render_destroy_plan import (  # noqa: E402
    collect_secret_values,
    destroy_order,
    render,
)

WORKFLOW = ROOT / ".github/workflows/terraform-teardown.yml"
PLAN_LOG = ROOT / "docs/teardown/destroy-plan.txt"
COST_DOC = ROOT / "docs/teardown/COST_ACCOUNTING.md"
EVIDENCE = ROOT / "docs/teardown/EVIDENCE_PRESERVATION.md"


def _load_stop():
    path = ROOT / "scripts/ci/stop_flink_statements.py"
    spec = importlib.util.spec_from_file_location("stop_flink_statements", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _instance(attrs, deps=None, index_key=None):
    inst = {"attributes": attrs, "dependencies": deps or []}
    if index_key is not None:
        inst["index_key"] = index_key
    return inst


def _resource(mode, type_name, name, instances):
    return {"mode": mode, "type": type_name, "name": name, "instances": instances}


class DestroySetTest(unittest.TestCase):
    def test_dependents_are_destroyed_before_dependencies(self):
        state = {
            "serial": 1,
            "terraform_version": "1.9.8",
            "lineage": "test",
            "resources": [
                _resource(
                    "managed",
                    "confluent_environment",
                    "detroit_transit",
                    [_instance({"id": "env-n9y8kv", "display_name": "detroit-transit-mesh"})],
                ),
                _resource(
                    "managed",
                    "confluent_kafka_cluster",
                    "detroit_transit",
                    [
                        _instance(
                            {"id": "lkc-81owqp7", "display_name": "detroit-transit-cluster"},
                            ["confluent_environment.detroit_transit"],
                        )
                    ],
                ),
                _resource(
                    "managed",
                    "confluent_kafka_topic",
                    "detroit_transit",
                    [
                        _instance(
                            {
                                "id": "lkc-81owqp7/detroit.transit.raw.vehicle_positions",
                                "topic_name": "detroit.transit.raw.vehicle_positions",
                            },
                            ["confluent_kafka_cluster.detroit_transit"],
                            index_key="detroit.transit.raw.vehicle_positions",
                        )
                    ],
                ),
            ],
        }
        text = render(
            state,
            artifact_id="artifact",
            artifact_created_at="2026-12-13T21:37:53Z",
            workflow_run="1",
        )
        order = text.split("## Destroy order", 1)[1]
        self.assertLess(
            order.index("confluent_kafka_topic.detroit_transit"),
            order.index("confluent_kafka_cluster.detroit_transit"),
        )
        self.assertLess(
            order.index("confluent_kafka_cluster.detroit_transit"),
            order.index("confluent_environment.detroit_transit"),
        )

    def test_secret_values_are_omitted(self):
        secret = "supersecretvalue99"
        state = {
            "serial": 2,
            "terraform_version": "1.9.8",
            "lineage": "test",
            "outputs": {"cluster_admin_api_secret": {"sensitive": True, "value": secret}},
            "resources": [
                _resource(
                    "managed",
                    "confluent_api_key",
                    "detroit_transit_admin",
                    [
                        _instance(
                            {
                                "id": "2QBKV3VUSK5LVVLT",
                                "display_name": "detroit-transit-cluster-admin-api-key",
                                "secret": secret,
                            }
                        )
                    ],
                )
            ],
        }
        found: set[str] = set()
        collect_secret_values(state, found)
        self.assertIn(secret, found)
        text = render(
            state,
            artifact_id="artifact",
            artifact_created_at="2026-12-13T21:37:53Z",
            workflow_run="1",
        )
        self.assertNotIn(secret, text)
        self.assertIn("2QBKV3VUSK5LVVLT", text)

    def test_count_index_dependency_alias(self):
        items = [
            {
                "address": "confluent_api_key.example[0]",
                "deps": ["confluent_service_account.example"],
                "labels": {},
                "mode": "managed",
            },
            {
                "address": "confluent_service_account.example[0]",
                "deps": [],
                "labels": {},
                "mode": "managed",
            },
        ]
        alias = {
            "confluent_api_key.example[0]": "confluent_api_key.example[0]",
            "confluent_service_account.example[0]": "confluent_service_account.example[0]",
            "confluent_service_account.example": "confluent_service_account.example[0]",
        }
        ordered = [item["address"] for item in destroy_order(items, alias)]
        self.assertEqual(
            ordered,
            ["confluent_api_key.example[0]", "confluent_service_account.example[0]"],
        )

    def test_committed_plan_names_the_billable_resources(self):
        text = PLAN_LOG.read_text(encoding="utf-8")
        for needle in (
            "source: offline terraform state walk",
            "terraform plan -destroy: not run",
            "confluent api: not called",
            "artifact_id: 16697698816",
            "state_serial: 150",
            "managed_destroy: 115",
            "flink_statements_in_state: 0",
            "summary: 0 to add, 0 to change, 115 to destroy.",
            "address_sha256: bdea75f99f8660a22c1102eaf707b677bb783dc03db114681aba3f237b491a5c",
            "env-n9y8kv",
            "lkc-81owqp7",
            "lfcp-mvx85ox",
            "lsrc-yoxm98j",
            "sa-kgmr6qm",
            "2QBKV3VUSK5LVVLT",
            "detroit.transit.insight_input",
            "detroit.transit.insights",
            "MISSING",
        ):
            if needle == "MISSING":
                self.assertNotIn(needle, text)
            else:
                self.assertIn(needle, text)
        order = text.split("## Destroy order", 1)[1]
        self.assertLess(
            order.index('confluent_kafka_topic.detroit_transit["detroit.transit.raw.vehicle_positions"]'),
            order.index("confluent_kafka_cluster.detroit_transit id=lkc-81owqp7"),
        )
        self.assertLess(
            order.index("confluent_kafka_cluster.detroit_transit id=lkc-81owqp7"),
            order.index("confluent_environment.detroit_transit id=env-n9y8kv"),
        )


class PlanGateTest(unittest.TestCase):
    def _plan(self, extra_changes=None, include_sr=True):
        changes = []
        ids = {
            "confluent_environment.detroit_transit": "env-n9y8kv",
            "confluent_kafka_cluster.detroit_transit": "lkc-81owqp7",
            "confluent_flink_compute_pool.detroit_transit": "lfcp-mvx85ox",
            "confluent_service_account.detroit_transit_admin": "sa-kgmr6qm",
            "confluent_api_key.detroit_transit_admin": "2QBKV3VUSK5LVVLT",
        }
        for address, ident in ids.items():
            changes.append(
                {
                    "address": address,
                    "change": {"actions": ["delete"], "before": {"id": ident}},
                }
            )
        changes.append(
            {
                "address": "data.confluent_schema_registry_cluster.detroit",
                "change": {"actions": ["read"], "before": {"id": "lsrc-yoxm98j"}},
            }
        )
        changes.extend(extra_changes or [])
        resources = []
        if include_sr:
            resources.append(
                {
                    "address": "data.confluent_schema_registry_cluster.detroit",
                    "mode": "data",
                    "type": "confluent_schema_registry_cluster",
                    "name": "detroit",
                    "values": {"id": "lsrc-yoxm98j"},
                }
            )
        return {
            "resource_changes": changes,
            "prior_state": {"values": {"root_module": {"resources": resources}}},
        }

    def test_accepts_delete_only_plan(self):
        addresses, errors = assess(self._plan())
        self.assertEqual(errors, [])
        self.assertIn("confluent_environment.detroit_transit", addresses)

    def test_rejects_creates_and_a_missing_registry(self):
        created = [{"address": "confluent_kafka_topic.extra", "change": {"actions": ["create"], "after": {}}}]
        _, errors = assess(self._plan(extra_changes=created, include_sr=False))
        self.assertTrue(any("action=" in error for error in errors))
        self.assertTrue(any("lsrc-yoxm98j" in error for error in errors))


class RedactTest(unittest.TestCase):
    def test_replaces_secret_values(self):
        secret = "cloud-api-secret-value"
        text, count = redact(f"key = {secret}\n", {secret})
        self.assertEqual(count, 1)
        self.assertNotIn(secret, text)
        self.assertIn("[redacted]", text)


class CostDraftTest(unittest.TestCase):
    def test_allocation_sums_to_the_envelope(self):
        total = sum((row[2] for row in ALLOCATION), Decimal("0"))
        self.assertEqual(total, ENVELOPE)
        self.assertEqual(figures()["planned"], ENVELOPE)

    def test_rate_estimate_matches_the_clocks(self):
        def hours(start, end):
            delta = end - start
            return Decimal(delta.days * 86400 + delta.seconds) / Decimal(3600)

        def usd(value):
            return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        fig = figures()
        self.assertEqual(fig["a1"], usd(hours(CLUSTER_FIRST_STATE, AS_OF) * ECKU_RATE))
        self.assertEqual(fig["a3"], usd(hours(ADVANCED_SINCE, AS_OF) * GOVERNANCE_RATE))
        self.assertEqual(fig["b3"], usd(hours(RTCE_CREATED, AS_OF) * CCU_RATE))
        self.assertEqual(fig["measured"], fig["a1"] + fig["a3"] + fig["b3"])
        self.assertLess(AS_OF, DEADLINE)
        self.assertLess(fig["measured"], Decimal("80"))
        self.assertLess(fig["measured_deadline"], Decimal("320"))
        self.assertEqual(fig["a1"], Decimal("34.85"))
        self.assertEqual(fig["a3"], Decimal("11.10"))
        self.assertEqual(fig["b3"], Decimal("1.20"))

    def test_committed_draft_matches_the_renderer(self):
        self.assertEqual(COST_DOC.read_text(encoding="utf-8"), render_markdown())
        text = COST_DOC.read_text(encoding="utf-8")
        self.assertIn("not retrieved", text)
        self.assertIn("Destroy has **not** run", text)
        self.assertIn("Do not append a remaining=0 row yet.", text)


class WorkflowOrderTest(unittest.TestCase):
    def test_plan_is_logged_before_apply_and_destroy_is_gated(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        steps = [
            "Require AWS credentials when state has AWS resources",
            "Terraform plan -destroy",
            "Redact destroy plan text",
            "Verify destroy plan",
            "Upload destroy plan log",
            "Decide execution gate",
            "Stop Flink statements",
            "Apply destroy plan",
        ]
        indexes = [text.index(step) for step in steps]
        self.assertEqual(indexes, sorted(indexes))
        self.assertNotIn("terraform destroy", text)
        self.assertNotIn("auto-approve", text)
        self.assertGreaterEqual(text.count("if: steps.gate.outputs.execute == 'true'"), 2)
        self.assertIn("if: always() && steps.plan.outcome == 'success'", text)
        self.assertIn('CONFIRM" == "DESTROY"', text)
        self.assertIn('ATLAS" == "ATLAS"', text)
        self.assertIn('FILED" == "FILED"', text)
        self.assertIn("terraform apply -input=false -no-color tfplan-destroy", text)
        self.assertIn("AWS_ACCESS_KEY_ID", text)
        self.assertIn("AWS_SECRET_ACCESS_KEY", text)


class StatementStopTest(unittest.TestCase):
    def test_refuses_without_execute_and_without_credentials(self):
        stop = _load_stop()
        saved = {name: os.environ.pop(name, None) for name in stop.REQUIRED_ENV}
        try:
            self.assertEqual(stop.main([]), 2)
            self.assertEqual(stop.main(["--execute"]), 1)
        finally:
            for name, value in saved.items():
                if value is not None:
                    os.environ[name] = value

    def test_parses_names_and_rejects_off_host_pagination(self):
        stop = _load_stop()
        rows = stop.statement_rows(
            {"data": [{"name": "detroit-transit-live-insights", "status": {"phase": "RUNNING"}}]}
        )
        self.assertEqual(rows, [("detroit-transit-live-insights", "RUNNING")])
        nxt = stop.next_page(
            {"metadata": {"next": "https://flink.us-east-1.aws.confluent.cloud/sql/v1/next"}},
            "https://flink.us-east-1.aws.confluent.cloud",
        )
        self.assertTrue(nxt.startswith("https://flink.us-east-1.aws.confluent.cloud/"))
        with self.assertRaises(ValueError):
            stop.next_page(
                {"metadata": {"next": "https://example.invalid/next"}},
                "https://flink.us-east-1.aws.confluent.cloud",
            )


class AwsStateTest(unittest.TestCase):
    def test_ignores_data_sources_and_lists_managed_buckets(self):
        state = {
            "resources": [
                {
                    "mode": "data",
                    "type": "aws_caller_identity",
                    "name": "current",
                    "instances": [{"index_key": 0, "attributes": {"id": "123"}}],
                },
                {
                    "mode": "managed",
                    "type": "aws_s3_bucket",
                    "name": "tableflow_iceberg",
                    "instances": [{"index_key": 0, "attributes": {"id": "detroit-transit-tableflow-1"}}],
                },
                {
                    "mode": "managed",
                    "type": "confluent_environment",
                    "name": "detroit_transit",
                    "instances": [{"attributes": {"id": "env-n9y8kv"}}],
                },
            ]
        }
        self.assertEqual(
            managed_aws_addresses(state),
            ["aws_s3_bucket.tableflow_iceberg[0]"],
        )
        self.assertEqual(managed_aws_addresses({"resources": []}), [])


class EvidenceTest(unittest.TestCase):
    def test_checklist_names_the_required_exports(self):
        text = EVIDENCE.read_text(encoding="utf-8")
        for needle in (
            "Stream Lineage screenshot",
            "Flink SQL",
            "Schemas",
            "SUBMISSION.md",
            "Cycle logs",
            "Tableflow Iceberg",
            "terraform-state-tableflow",
            "env-n9y8kv",
            "lsrc-yoxm98j",
        ):
            self.assertIn(needle, text)
        inventory = (ROOT / "docs/teardown/tableflow-iceberg-inventory.md").read_text(encoding="utf-8")
        self.assertIn("terraform/tableflow-iceberg", inventory)
        self.assertIn("terraform-state-tableflow", inventory)
        self.assertIn("terraform -chdir=terraform/tableflow-iceberg destroy", inventory)
        self.assertNotIn("tableflow_iceberg[0]", inventory)
        self.assertNotIn("tableflow_s3_access[0]", inventory)


class ClockTest(unittest.TestCase):
    def test_deadline_is_sunday_night_pacific(self):
        pst = timezone(timedelta(hours=-8))
        self.assertEqual(DEADLINE.astimezone(pst).strftime("%Y-%m-%d %H:%M"), "2026-12-13 23:59")
        self.assertEqual(AS_OF.astimezone(pst).strftime("%Y-%m-%d %H:%M"), "2026-12-13 17:42")


if __name__ == "__main__":
    unittest.main()
