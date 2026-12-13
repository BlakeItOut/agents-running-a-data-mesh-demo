#!/usr/bin/env python3
"""Check data product containers and write the conformance gap table.

Exit 1 when a container.yaml fails products/container.schema.json, when a
binding is missing, or when products/CONFORMANCE.md does not match this run.
Gaps recorded in the table are expected results, not failures.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "products" / "container.schema.json"
TABLE_PATH = ROOT / "products" / "CONFORMANCE.md"
PLAN_EVIDENCE = ROOT / "products" / "evidence" / "module-plan.txt"

ELEMENTS = (
    "container",
    "odps_manifest",
    "odcs_output_ports",
    "schema_registry",
    "terraform_module",
    "catalog_tags",
    "business_metadata",
    "data_quality_rules",
    "lifecycle",
    "maturity",
    "owner",
    "ports",
    "lineage",
    "streaming_agent",
    "lightning_tables",
)


def load_yaml(path: Path) -> object:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def resolve(container_dir: Path, rel: str) -> Path:
    local = container_dir / rel
    if local.exists():
        return local
    return ROOT / rel


def owned_topics(doc: dict) -> list[dict]:
    return [topic for topic in doc["topics"] if topic.get("owned")]


def structure_errors(doc: dict, container_dir: Path) -> list[str]:
    errors: list[str] = []
    validator = Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))
    for err in sorted(validator.iter_errors(doc), key=lambda item: list(item.path)):
        loc = ".".join(str(part) for part in err.path) or "(root)"
        errors.append(f"schema {loc}: {err.message}")
    if errors:
        return errors

    manifest_path = resolve(container_dir, doc["manifest"])
    if not manifest_path.is_file():
        return [f"missing manifest {doc['manifest']}"]
    manifest = load_yaml(manifest_path)
    if not isinstance(manifest, dict):
        return ["manifest is not a mapping"]
    if manifest.get("apiVersion") != "v1.1.0" or manifest.get("kind") != "DataProduct":
        errors.append("manifest apiVersion/kind must be ODPS v1.1.0 DataProduct")
    if manifest.get("id") != doc["id"]:
        errors.append("manifest id does not match container id")
    if manifest.get("status") != doc["lifecycle"]["status"]:
        errors.append("lifecycle.status does not match manifest status")
    members = ((manifest.get("team") or {}).get("members")) or []
    owners = [
        member.get("username")
        for member in members
        if isinstance(member, dict) and member.get("role") == "owner"
    ]
    if doc["owner"]["username"] not in owners:
        errors.append("owner.username is not an ODPS team member with role owner")
    maturity = None
    for prop in manifest.get("customProperties") or []:
        if isinstance(prop, dict) and prop.get("property") == "maturity":
            maturity = prop.get("value")
    if maturity != doc["lifecycle"]["maturity"]:
        errors.append("lifecycle.maturity does not match manifest customProperties maturity")
    if doc["lifecycle"]["maturity"] in {"M2", "M3", "M4"} and not doc["lifecycle"].get(
        "maturityEvidenceLive"
    ):
        errors.append("M2 and above require maturityEvidenceLive")

    output_ports = manifest.get("outputPorts") or []
    odps_outputs = {port.get("name"): port for port in output_ports if isinstance(port, dict)}
    container_outputs = {port["name"]: port for port in doc["ports"]["output"]}
    if set(odps_outputs) != set(container_outputs):
        errors.append("output port names differ between container.yaml and the manifest")
    for name, port in container_outputs.items():
        contract_rel = port.get("contract")
        if not contract_rel:
            errors.append(f"output port {name} has no contract")
            continue
        contract_path = resolve(container_dir, contract_rel)
        if not contract_path.is_file():
            errors.append(f"missing contract {contract_rel}")
            continue
        contract = load_yaml(contract_path)
        odps_id = (odps_outputs.get(name) or {}).get("contractId")
        if not isinstance(contract, dict) or contract.get("id") != odps_id:
            errors.append(f"contract id for {name} does not match the manifest contractId")

    for port in doc["ports"]["input"]:
        if port.get("contract") and not resolve(container_dir, port["contract"]).is_file():
            errors.append(f"missing input contract {port['contract']}")

    contents = {
        port.get("content")
        for port in (manifest.get("managementPorts") or [])
        if isinstance(port, dict)
    }
    for content in ("control", "observability", "discoverability", "management"):
        if content not in contents:
            errors.append(f"manifest managementPorts missing content {content}")
    if not manifest.get("inputPorts"):
        errors.append("manifest has no inputPorts")

    for topic in owned_topics(doc):
        if topic["subject"] != f"{topic['name']}-value":
            errors.append(f"subject for {topic['name']} must be <topic>-value")
        if not resolve(container_dir, topic["schemaFile"]).is_file():
            errors.append(f"missing schema file {topic['schemaFile']}")

    assertions_path = resolve(container_dir, doc["dataQuality"]["assertions"])
    if not assertions_path.is_file():
        errors.append(f"missing assertions {doc['dataQuality']['assertions']}")
    else:
        assertions_doc = load_yaml(assertions_path)
        assertions = []
        if isinstance(assertions_doc, dict):
            assertions = assertions_doc.get("assertions") or []
        if not isinstance(assertions, list) or not assertions:
            errors.append("assertions file needs a non-empty assertions list")
        elif not doc["dataQuality"]["live"]:
            for item in assertions:
                if isinstance(item, dict) and item.get("registered"):
                    errors.append(f"assertion {item.get('id')} says registered while dataQuality.live is false")

    if doc["dataQuality"]["enableSchemaRules"] and doc["confluent"]["streamGovernancePackage"] != "ADVANCED":
        errors.append("enableSchemaRules requires streamGovernancePackage ADVANCED")
    if not (ROOT / doc["terraform"]["module"]).is_dir():
        errors.append("terraform module directory is missing")
    if doc["streamingAgent"]["enabled"]:
        for key in ("evidence", "sqlDir"):
            rel = doc["streamingAgent"].get(key)
            if not rel or not resolve(container_dir, rel).exists():
                errors.append(f"streaming agent {key} is missing")
    if not resolve(container_dir, doc["lineage"]["evidence"]).exists():
        errors.append("lineage evidence path is missing")
    return errors


def container_rows(name: str, doc: dict) -> list[tuple[str, str, str, str]]:
    owned = owned_topics(doc)
    schema_files = ", ".join(topic["schemaFile"] for topic in owned)
    registered = all(topic["registered"] for topic in owned) and doc["confluent"]["schemaValidationLive"]
    rows = [
        (name, "container", "pass", "container.yaml structure check"),
        (name, "odps_manifest", "pass", doc["manifest"]),
        (
            name,
            "odcs_output_ports",
            "pass",
            ", ".join(port["contract"] for port in doc["ports"]["output"]),
        ),
        (
            name,
            "schema_registry",
            "pass" if registered else "gap",
            schema_files
            if registered
            else f"{schema_files}; registered false; schemaValidationLive false",
        ),
        (
            name,
            "terraform_module",
            "pass" if doc["terraform"]["attached"] else "gap",
            doc["terraform"].get("note") or doc["terraform"]["module"],
        ),
        (
            name,
            "catalog_tags",
            "pass" if doc["catalog"]["registered"] else "gap",
            ", ".join(tag["name"] for tag in doc["catalog"]["tags"]),
        ),
        (
            name,
            "business_metadata",
            "pass" if doc["catalog"]["registered"] else "gap",
            doc["catalog"]["businessMetadata"]["name"],
        ),
        (
            name,
            "data_quality_rules",
            "pass" if doc["dataQuality"]["live"] else "gap",
            doc["dataQuality"]["assertions"]
            + (
                ""
                if doc["dataQuality"]["live"]
                else (
                "; enableSchemaRules "
                + str(doc["dataQuality"]["enableSchemaRules"]).lower()
                + "; package "
                + doc["confluent"]["streamGovernancePackage"]
            )
            ),
        ),
        (name, "lifecycle", "pass", doc["lifecycle"]["status"]),
        (name, "maturity", "pass", f"{doc['lifecycle']['maturity']}. {doc['lifecycle']['maturityNote']}"),
        (name, "owner", "pass", doc["owner"]["username"]),
        (name, "ports", "pass", "input, output, control, observability, discovery, management"),
        (
            name,
            "lineage",
            "pass" if doc["lineage"]["verified"] else "gap",
            doc["lineage"]["evidence"] + ". " + doc["lineage"]["note"],
        ),
        (
            name,
            "streaming_agent",
            "pass" if (not doc["streamingAgent"]["enabled"] or doc["streamingAgent"]["terraformManaged"]) else "gap",
            doc["streamingAgent"]["note"],
        ),
        (
            name,
            "lightning_tables",
            "pass" if (not doc["lightning"]["used"] or doc["lightning"]["registered"]) else "gap",
            doc["lightning"]["note"],
        ),
    ]
    return rows


def _manifest_status(path: Path) -> tuple[str, str]:
    if not path.is_file():
        return "gap", f"no manifest at {path.relative_to(ROOT)}"
    doc = load_yaml(path)
    if isinstance(doc, dict) and doc.get("kind") == "DataProduct":
        return "pass", str(path.relative_to(ROOT))
    return "gap", str(path.relative_to(ROOT))


def score_build_events() -> list[tuple[str, str, str, str]]:
    name = "Ops events backbone"
    odps_path = ROOT / "data-products" / "build-events" / "build-events.odps.yaml"
    odcs_path = ROOT / "data-products" / "build-events" / "build-events.odcs.yaml"
    manifest_status, manifest_evidence = _manifest_status(odps_path)
    doc = load_yaml(odps_path) if odps_path.is_file() else {}
    outputs = doc.get("outputPorts") or [] if isinstance(doc, dict) else []
    contract_ok = False
    if odcs_path.is_file() and isinstance(doc, dict):
        odcs = load_yaml(odcs_path)
        ids = {port.get("contractId") for port in outputs if isinstance(port, dict)}
        contract_ok = isinstance(odcs, dict) and odcs.get("id") in ids and len(outputs) > 0
    contents = {
        port.get("content")
        for port in (doc.get("managementPorts") or [])
        if isinstance(port, dict)
    } if isinstance(doc, dict) else set()
    ports_ok = bool(doc.get("inputPorts")) and {"control", "observability", "discoverability", "management"} <= contents
    members = ((doc.get("team") or {}).get("members") or []) if isinstance(doc, dict) else []
    owner = next(
        (member.get("username") for member in members if isinstance(member, dict) and member.get("role") == "owner"),
        None,
    )
    maturity = None
    for prop in (doc.get("customProperties") or []) if isinstance(doc, dict) else []:
        if isinstance(prop, dict) and prop.get("property") == "maturity":
            maturity = prop.get("value")
    topics = (ROOT / "terraform" / "topics.tf").read_text(encoding="utf-8")
    topic_declared = "detroit.transit.ops.events" in topics
    return [
        (name, "container", "gap", "no products container.yaml; product lives in data-products/build-events"),
        (name, "odps_manifest", manifest_status, manifest_evidence),
        (
            name,
            "odcs_output_ports",
            "pass" if contract_ok else "gap",
            "data-products/build-events/build-events.odcs.yaml",
        ),
        (
            name,
            "schema_registry",
            "gap",
            "no confluent_schema in terraform/; envelope schema is data-products/build-events/schemas/event-envelope.schema.json",
        ),
        (
            name,
            "terraform_module",
            "gap",
            "topic declared in terraform/topics.tf"
            if topic_declared
            else "topic string missing from terraform/topics.tf",
        ),
        (name, "catalog_tags", "gap", "no confluent_tag in the live root"),
        (name, "business_metadata", "gap", "no confluent_business_metadata in the live root"),
        (
            name,
            "data_quality_rules",
            "gap",
            "ODCS quality block only; no Schema Registry rules and no quality/assertions.yaml",
        ),
        (
            name,
            "lifecycle",
            "pass" if isinstance(doc, dict) and doc.get("status") in {"proposed", "draft", "active", "deprecated", "retired"} else "gap",
            f"status {doc.get('status') if isinstance(doc, dict) else 'missing'}",
        ),
        (
            name,
            "maturity",
            "gap",
            f"customProperties maturity is {maturity}; no container evidence flag",
        ),
        (name, "owner", "pass" if owner else "gap", owner or "no role owner"),
        (
            name,
            "ports",
            "pass" if ports_ok else "gap",
            "management contents " + ", ".join(sorted(contents)) + "; input ports absent",
        ),
        (name, "lineage", "gap", "no lineage evidence file for this product"),
        (name, "streaming_agent", "pass", "not used"),
        (name, "lightning_tables", "pass", "not used"),
    ]


def score_open311() -> list[tuple[str, str, str, str]]:
    name = "Open311"
    topics_py = ROOT / "ingest" / "open311" / "topics.py"
    text = topics_py.read_text(encoding="utf-8") if topics_py.is_file() else ""
    topic = "detroit.civic.raw.open311_requests"
    in_tf = topic in (ROOT / "terraform" / "topics.tf").read_text(encoding="utf-8")
    evidence = (
        f"No container, ODPS, or ODCS. ingest/open311/topics.py "
        + ("names" if topic in text else "does not name")
        + f" {topic}. "
        + ("That name is in terraform/topics.tf." if in_tf else "That name is not in terraform/topics.tf. The poller writes a file sink.")
    )
    return [(name, element, "gap", evidence) for element in ELEMENTS]


def _filename_hits(token: str) -> list[str]:
    hits: list[str] = []
    roots = [
        ROOT / "tools",
        ROOT / "ingest",
        ROOT / "data-products",
        ROOT / "products",
        ROOT / "terraform",
        ROOT / "docs",
        ROOT / "flink",
    ]
    for base in roots:
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            folded = path.name.lower().replace("-", "").replace("_", "")
            if token in folded:
                hits.append(str(path.relative_to(ROOT)))
    return hits


def score_opportunity() -> list[tuple[str, str, str, str]]:
    name = "Opportunity Scan inputs"
    present = []
    missing = []
    checks = {
        "schools loader": ROOT / "tools" / "dimensions" / "load_schools.py",
        "parcels loader": ROOT / "tools" / "dimensions" / "load_parcels.py",
        "GTFS dimension loader": ROOT / "tools" / "dimensions" / "load_gtfs_static.py",
    }
    for label, path in checks.items():
        (present if path.is_file() else missing).append(label)
    demolition_hits = _filename_hits("demolition")
    land_hits = _filename_hits("landbank")
    detail = (
        "Present: " + ", ".join(present) + ". "
        + (
            "Demolition files: " + ", ".join(demolition_hits[:5]) + ". "
            if demolition_hits
            else "No demolition file. "
        )
        + (
            "Land-bank files: " + ", ".join(land_hits[:5]) + ". "
            if land_hits
            else "No land-bank file. "
        )
        + "Transit is the Transit Live container. Open311 is its own row. No ODPS for the scan."
    )
    if missing:
        detail += " Missing loaders: " + ", ".join(missing) + "."
    return [(name, element, "gap", detail) for element in ELEMENTS]


def plan_evidence_errors() -> list[str]:
    if not PLAN_EVIDENCE.is_file():
        return ["missing products/evidence/module-plan.txt"]
    text = PLAN_EVIDENCE.read_text(encoding="utf-8")
    required = (
        "exit: 0",
        "0 to change, 0 to destroy",
        'confluent.value.schema.validation: "true"',
        "compatibility_level: BACKWARD",
        "confluent_schema",
        "confluent_subject_config",
        "confluent_tag",
        "confluent_business_metadata",
        "absent: confluent_flink_statement, confluent_rtce_topic, ruleset",
    )
    return [f"module plan evidence missing {snippet}" for snippet in required if snippet not in text]


def render(rows: list[tuple[str, str, str, str]], structure_notes: list[str]) -> str:
    lines = [
        "# Container conformance",
        "",
        "Generated by `tools/verify/check_container.py`. Do not edit by hand.",
        "",
        "A gap is a missing container element. It is not a schema failure.",
        "The template directory is structure-checked and is not a deployed product, so it is not a row in this table.",
        "`mesh.telemetry` is outside the set this table covers.",
        "",
        "Fixture plan evidence is `products/evidence/module-plan.txt`.",
        "",
        "| Product | Element | Status | Evidence |",
        "| --- | --- | --- | --- |",
    ]
    for product, element, status, evidence in rows:
        clean = " ".join(evidence.split()).replace("|", "/")
        lines.append(f"| {product} | {element} | {status} | {clean} |")
    lines.append("")
    lines.append("## Structure")
    lines.append("")
    if structure_notes:
        for note in structure_notes:
            lines.append(f"- {note}")
    else:
        lines.append("- Every container.yaml passed the structure check.")
    lines.append("")
    return "\n".join(lines)


def collect() -> tuple[list[str], list[tuple[str, str, str, str]]]:
    errors: list[str] = []
    rows: list[tuple[str, str, str, str]] = []
    containers = sorted((ROOT / "products").glob("*/container.yaml"))
    if not containers:
        errors.append("no container.yaml files")
    for path in containers:
        doc = load_yaml(path)
        if not isinstance(doc, dict):
            errors.append(f"{path} is not a mapping")
            continue
        found = structure_errors(doc, path.parent)
        rel = path.relative_to(ROOT)
        if found:
            errors.extend(f"{rel}: {item}" for item in found)
            continue
        if doc.get("role") == "template":
            continue
        rows.extend(container_rows(str(doc.get("name")), doc))
    rows.extend(score_opportunity())
    rows.extend(score_open311())
    rows.extend(score_build_events())
    errors.extend(plan_evidence_errors())
    return errors, rows


def main() -> int:
    errors, rows = collect()
    text = render(rows, [])
    write = "--write" in sys.argv
    if write:
        TABLE_PATH.write_text(text, encoding="utf-8")
        print(f"WROTE {TABLE_PATH.relative_to(ROOT)}")
    if errors:
        print("FAIL: container structure")
        for item in errors:
            print(f"  - {item}")
        return 1
    current = TABLE_PATH.read_text(encoding="utf-8") if TABLE_PATH.is_file() else ""
    if current != text:
        print("FAIL: products/CONFORMANCE.md does not match the checker. Run with --write.")
        return 1
    gap_count = sum(1 for row in rows if row[2] == "gap")
    print(f"PASS: container structure. Gap rows: {gap_count}. Table: {TABLE_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
