#!/usr/bin/env python3
"""Check a `terraform show -json` destroy plan before any apply.

Fails closed unless the plan only deletes, and the delete set includes the
Detroit environment, Standard cluster, Flink pool, admin service account, and
that account's API key. Writes resource addresses only (no attribute values).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

REQUIRED_DELETES = {
    "confluent_environment.detroit_transit": "env-n9y8kv",
    "confluent_kafka_cluster.detroit_transit": "lkc-81owqp7",
    "confluent_flink_compute_pool.detroit_transit": "lfcp-mvx85ox",
    "confluent_service_account.detroit_transit_admin": "sa-kgmr6qm",
    "confluent_api_key.detroit_transit_admin": "2QBKV3VUSK5LVVLT",
}
REQUIRED_DATA_SOURCE = ("confluent_schema_registry_cluster.detroit", "lsrc-yoxm98j")


def _walk_resources(module: dict[str, Any]):
    for resource in module.get("resources") or []:
        if isinstance(resource, dict):
            yield resource
    for child in module.get("child_modules") or []:
        if isinstance(child, dict):
            yield from _walk_resources(child)


def assess(plan: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return (delete addresses, error strings). Errors empty means the plan may be applied."""
    errors: list[str] = []
    deletes: dict[str, str | None] = {}
    changes = plan.get("resource_changes") or []
    if not isinstance(changes, list):
        return [], ["resource_changes is not a list"]
    for change in changes:
        if not isinstance(change, dict):
            errors.append("resource change is not an object")
            continue
        address = str(change.get("address") or "")
        actions = (change.get("change") or {}).get("actions") or []
        if actions in (["no-op"], ["read"]):
            continue
        if actions != ["delete"]:
            errors.append(f"{address or '(no address)'} action={actions}")
            continue
        before = (change.get("change") or {}).get("before") or {}
        ident = before.get("id") if isinstance(before, dict) else None
        deletes[address] = ident if isinstance(ident, str) else None

    for address, ident in REQUIRED_DELETES.items():
        if deletes.get(address) != ident:
            errors.append(f"missing delete {address} id={ident} (found {deletes.get(address)})")

    prior = ((plan.get("prior_state") or {}).get("values") or {}).get("root_module") or {}
    found_sr = False
    if isinstance(prior, dict):
        for resource in _walk_resources(prior):
            if resource.get("address") == REQUIRED_DATA_SOURCE[0] or (
                resource.get("type") == "confluent_schema_registry_cluster"
                and resource.get("name") == "detroit"
            ):
                values = resource.get("values") or {}
                if isinstance(values, dict) and values.get("id") == REQUIRED_DATA_SOURCE[1]:
                    found_sr = True
    if not found_sr:
        errors.append(
            f"missing data source {REQUIRED_DATA_SOURCE[0]} id={REQUIRED_DATA_SOURCE[1]}"
        )
    return sorted(deletes), errors


def write_resources(path: Path, addresses: list[str]) -> None:
    lines = [f"delete {len(addresses)}", *[f"- {address}" for address in addresses], ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-json", type=Path, required=True)
    parser.add_argument("--resources-out", type=Path, required=True)
    args = parser.parse_args(argv)
    plan = json.loads(args.plan_json.read_text(encoding="utf-8"))
    addresses, errors = assess(plan)
    write_resources(args.resources_out, addresses)
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print(f"PASS: destroy plan deletes {len(addresses)} resources, including the billable ids")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
