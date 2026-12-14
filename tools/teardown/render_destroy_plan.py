#!/usr/bin/env python3
"""Redacted destroy set from a Terraform state file.

Walks managed resources already stored in state. Does not run Terraform and
does not call Confluent. The teardown workflow is what runs
``terraform plan -destroy`` and uploads that stdout before any apply.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

SECRET_PARTS = ("secret", "password", "token", "credential", "sasl")

# Public resource ids this environment's teardown must include. Checked only
# when --require-billable is set (the committed log uses that flag).
REQUIRED_BILLABLE = (
    ("confluent_environment.detroit_transit", "env-n9y8kv"),
    ("confluent_kafka_cluster.detroit_transit", "lkc-81owqp7"),
    ("confluent_flink_compute_pool.detroit_transit", "lfcp-mvx85ox"),
    ("confluent_service_account.detroit_transit_admin", "sa-kgmr6qm"),
    ("confluent_api_key.detroit_transit_admin", "2QBKV3VUSK5LVVLT"),
)
REQUIRED_DATA_SOURCE = ("data.confluent_schema_registry_cluster.detroit", "lsrc-yoxm98j")


def _secret_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in SECRET_PARTS)


def collect_secret_values(obj: Any, found: set[str]) -> None:
    """Record string values stored under secret-like keys. Never returns them."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if _secret_key(str(key)) and isinstance(value, str) and len(value) >= 8:
                found.add(value)
            else:
                collect_secret_values(value, found)
    elif isinstance(obj, list):
        for value in obj:
            collect_secret_values(value, found)


def _address(base: str, index_key: Any) -> str:
    if index_key is None:
        return base
    if isinstance(index_key, str):
        return f'{base}["{index_key}"]'
    return f"{base}[{index_key}]"


def _labels(attrs: dict[str, Any]) -> dict[str, str]:
    labels: dict[str, str] = {}
    for key in ("id", "display_name", "topic_name", "statement_name", "name"):
        value = attrs.get(key)
        if isinstance(value, str) and value and not _secret_key(key):
            labels[key] = value
    governance = attrs.get("stream_governance")
    if isinstance(governance, list) and governance and isinstance(governance[0], dict):
        package = governance[0].get("package")
        if isinstance(package, str):
            labels["package"] = package
    for key in ("cloud", "region", "availability"):
        value = attrs.get(key)
        if isinstance(value, str) and value:
            labels[key] = value
    max_cfu = attrs.get("max_cfu")
    if isinstance(max_cfu, int):
        labels["max_cfu"] = str(max_cfu)
    return labels


def _items(state: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    items: list[dict[str, Any]] = []
    by_base: dict[str, list[str]] = {}
    for resource in state.get("resources") or []:
        if not isinstance(resource, dict):
            continue
        base = f"{resource.get('type')}.{resource.get('name')}"
        instances = resource.get("instances") or []
        if not isinstance(instances, list):
            continue
        for instance in instances:
            if not isinstance(instance, dict):
                continue
            address = _address(base, instance.get("index_key", None))
            attrs = instance.get("attributes") or {}
            if not isinstance(attrs, dict):
                attrs = {}
            deps = instance.get("dependencies") or []
            if not isinstance(deps, list):
                deps = []
            mode = str(resource.get("mode") or "")
            item = {
                "address": address,
                "base": base,
                "mode": mode,
                "labels": _labels(attrs),
                "deps": [dep for dep in deps if isinstance(dep, str)],
            }
            items.append(item)
            if mode == "managed":
                by_base.setdefault(base, []).append(address)
    alias: dict[str, str] = {}
    for base, addresses in by_base.items():
        for address in addresses:
            alias[address] = address
        if len(addresses) == 1:
            alias[base] = addresses[0]
    return items, alias


def destroy_order(managed: list[dict[str, Any]], alias: dict[str, str]) -> list[dict[str, Any]]:
    """Dependents first. State edges point at the resource this one depends on."""
    by_address = {item["address"]: item for item in managed}
    indegree = {item["address"]: 0 for item in managed}
    resolved: dict[str, list[str]] = {}
    for item in managed:
        targets: list[str] = []
        for dep in item["deps"]:
            if dep.startswith("data."):
                continue
            target = alias.get(dep)
            if target is None or target not in by_address or target == item["address"]:
                continue
            targets.append(target)
        # Unique, stable.
        seen: list[str] = []
        for target in targets:
            if target not in seen:
                seen.append(target)
        resolved[item["address"]] = seen
        for target in seen:
            indegree[target] += 1

    queue = sorted(address for address, degree in indegree.items() if degree == 0)
    order: list[str] = []
    while queue:
        address = queue.pop(0)
        order.append(address)
        for target in resolved[address]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
                queue.sort()
    if len(order) != len(managed):
        leftover = sorted(set(by_address) - set(order))
        order.extend(leftover)
    return [by_address[address] for address in order]


def _line(item: dict[str, Any]) -> str:
    labels = item["labels"]
    extra = " ".join(f"{key}={labels[key]}" for key in sorted(labels) if key != "id")
    ident = labels.get("id", "")
    if extra:
        return f"{item['address']} id={ident} {extra}"
    return f"{item['address']} id={ident}"


def render(
    state: dict[str, Any],
    *,
    artifact_id: str,
    artifact_created_at: str,
    workflow_run: str,
) -> str:
    items, alias = _items(state)
    managed = [item for item in items if item["mode"] == "managed"]
    data_sources = [item for item in items if item["mode"] == "data"]
    ordered = destroy_order(managed, alias)
    addresses = [item["address"] for item in ordered]
    digest = hashlib.sha256("\n".join(addresses).encode("utf-8")).hexdigest()
    topic_names = sorted(
        item["labels"]["topic_name"]
        for item in managed
        if item["address"].startswith("confluent_kafka_topic.") and "topic_name" in item["labels"]
    )
    # id looks like lsrc-.../subject/latest. Subject is the middle piece.
    schema_topics = []
    for item in managed:
        if not item["address"].startswith("confluent_schema."):
            continue
        ident = item["labels"].get("id", "")
        parts = ident.split("/")
        if len(parts) >= 2 and parts[1].endswith("-value"):
            schema_topics.append(parts[1][: -len("-value")])
    schema_topics = sorted(set(schema_topics))
    topics_without_resource = [name for name in schema_topics if name not in topic_names]
    statement_count = sum(1 for item in managed if item["address"].startswith("confluent_flink_statement."))

    lines = [
        "source: offline terraform state walk",
        "terraform plan -destroy: not run",
        "confluent api: not called",
        f"artifact_id: {artifact_id}",
        f"artifact_created_at: {artifact_created_at}",
        f"workflow_run: {workflow_run}",
        f"state_serial: {state.get('serial')}",
        f"terraform_version: {state.get('terraform_version')}",
        f"lineage: {state.get('lineage')}",
        f"managed_destroy: {len(ordered)}",
        f"data_sources_not_destroyed: {len(data_sources)}",
        f"flink_statements_in_state: {statement_count}",
        f"address_sha256: {digest}",
        f"summary: 0 to add, 0 to change, {len(ordered)} to destroy.",
        "",
        "This file is the destroy set recorded in state. It is not stdout from",
        "`terraform plan -destroy`. The teardown workflow runs that command,",
        "redacts the text, uploads it, and only then may apply the saved plan.",
        "The order below is state dependency order (dependents first).",
        "Terraform's own graph decides the order when that saved plan is applied.",
        "",
        "## Billable identities",
        "",
    ]
    by_address = {item["address"]: item for item in managed}
    for address, ident in REQUIRED_BILLABLE:
        item = by_address.get(address)
        got = item["labels"].get("id") if item else None
        status = "in destroy set" if got == ident else f"MISSING (found {got})"
        lines.append(f"- {address} {ident} — {status}")
    sr = next(
        (
            item
            for item in data_sources
            if item["base"] == "confluent_schema_registry_cluster.detroit"
        ),
        None,
    )
    sr_id = sr["labels"].get("id") if sr else None
    sr_status = (
        "data source; removed with the environment, not its own destroy action"
        if sr_id == REQUIRED_DATA_SOURCE[1]
        else f"MISSING (found {sr_id})"
    )
    lines.append(f"- {REQUIRED_DATA_SOURCE[0]} {REQUIRED_DATA_SOURCE[1]} — {sr_status}")
    lines.append("")
    lines.append("## Data sources (not destroyed)")
    lines.append("")
    for item in sorted(data_sources, key=lambda row: row["address"]):
        lines.append(f"- {_line(item)}")
    lines.append("")
    lines.append("## Kafka topics with their own destroy action")
    lines.append("")
    if topic_names:
        lines.extend(f"- {name}" for name in topic_names)
    else:
        lines.append("- (none)")
    lines.append("")
    lines.append("## Schema subjects with no kafka topic resource in this state")
    lines.append("")
    lines.append("These subjects are destroyed. The topic, if it exists only on the cluster,")
    lines.append("is removed when lkc-81owqp7 is destroyed. It has no separate topic action.")
    lines.append("")
    if topics_without_resource:
        lines.extend(f"- {name}" for name in topics_without_resource)
    else:
        lines.append("- (none)")
    lines.append("")
    lines.append("## Destroy order (dependents first)")
    lines.append("")
    for index, item in enumerate(ordered, start=1):
        lines.append(f"{index:03d} {_line(item)}")
    lines.append("")
    return "\n".join(lines)


def assert_no_secrets(text: str, secrets: set[str]) -> None:
    leaked = [value for value in secrets if value in text]
    if leaked:
        raise SystemExit(
            f"refusing to write plan log: {len(leaked)} state secret value(s) would be included"
        )


def missing_billable(text: str) -> list[str]:
    missing = []
    for address, ident in REQUIRED_BILLABLE:
        if address not in text or ident not in text:
            missing.append(f"{address} {ident}")
    address, ident = REQUIRED_DATA_SOURCE
    if address not in text or ident not in text:
        missing.append(f"{address} {ident}")
    return missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--artifact-id", required=True)
    parser.add_argument("--artifact-created-at", required=True)
    parser.add_argument("--workflow-run", required=True)
    parser.add_argument(
        "--require-billable",
        action="store_true",
        help="Exit if the Detroit billable ids are not in the destroy set",
    )
    args = parser.parse_args(argv)

    state = json.loads(args.state.read_text(encoding="utf-8"))
    secrets: set[str] = set()
    collect_secret_values(state, secrets)
    text = render(
        state,
        artifact_id=args.artifact_id,
        artifact_created_at=args.artifact_created_at,
        workflow_run=args.workflow_run,
    )
    assert_no_secrets(text, secrets)
    if args.require_billable:
        missing = missing_billable(text)
        if missing:
            raise SystemExit("billable ids missing from destroy set: " + ", ".join(missing))
        if "MISSING" in text:
            raise SystemExit("billable identity check failed")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {args.out} ({text.count(chr(10)) + 1} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
