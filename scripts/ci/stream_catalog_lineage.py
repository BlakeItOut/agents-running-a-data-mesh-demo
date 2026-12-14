#!/usr/bin/env python3
"""Read Stream Catalog lineage for Detroit Transit Live and delete the key it mints.

Stream Catalog lives on the Schema Registry endpoint, not on the Kafka REST
host, the Flink REST host, or api.confluent.cloud. Kafka and Flink API keys
are the wrong scope for that host (401). A path on the wrong host is 404.

This script uses the Cloud API key to mint a short-lived Schema Registry key
for the Flink statements runner (EnvironmentAdmin, sa-9w29p0y), reads catalog
entities, and deletes that key before exiting. It never writes secrets.

Optional KAFKA_API_KEY / FLINK_API_KEY env vars are probed only to record the
status code of the same URLs. Their secrets are not written.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ENV_ID = os.environ.get("DETROIT_ENV_ID", "env-n9y8kv")
CLUSTER_ID = os.environ.get("DETROIT_KAFKA_CLUSTER_ID", "lkc-81owqp7")
SR_ID_HINT = "lsrc-yoxm98j"
OWNER_SA = os.environ.get("DETROIT_SR_OWNER_SA", "sa-9w29p0y")
TOPIC = "detroit.transit.enriched.vehicle_positions"
RAW_TOPIC = "detroit.transit.raw.vehicle_positions"


def _basic(key: str, secret: str) -> str:
    return base64.b64encode(f"{key}:{secret}".encode()).decode()


def _request(
    url: str,
    auth: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    timeout: int = 60,
) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Basic {auth}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            if not raw:
                return resp.status, None
            try:
                return resp.status, json.loads(raw.decode())
            except json.JSONDecodeError:
                return resp.status, raw.decode("utf-8", "replace")[:240]
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        return exc.code, detail


def _status_row(credential: str, url: str, status: int, body: Any) -> dict[str, Any]:
    snippet = body if isinstance(body, str) else ""
    # Drop anything that could echo a credential. Status text from Confluent is short.
    if "secret" in snippet.lower() or "api_key" in snippet.lower():
        snippet = "(redacted)"
    return {
        "credential": credential,
        "method": "GET",
        "url": url,
        "status": status,
        "snippet": snippet[:240],
    }


def _relationship_summary(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    entity = payload.get("entity") or payload
    rel = entity.get("relationshipAttributes") if isinstance(entity, dict) else None
    if not isinstance(rel, dict):
        return {"top_keys": sorted(payload.keys())[:12]}
    summary: dict[str, Any] = {"relationship_keys": sorted(rel.keys())}

    def _names(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        out = []
        for item in value[:12]:
            if isinstance(item, dict):
                out.append(
                    str(
                        item.get("displayText")
                        or item.get("typeName")
                        or item.get("guid")
                        or "item"
                    )
                )
        return out

    for name in ("inputToProcesses", "outputFromProcesses"):
        summary[name] = _names(rel.get(name))
        summary[f"{name}_count"] = len(rel.get(name) or []) if isinstance(rel.get(name), list) else None
    attrs = entity.get("attributes") if isinstance(entity, dict) else None
    if isinstance(attrs, dict):
        summary["qualifiedName"] = attrs.get("qualifiedName")
        summary["name"] = attrs.get("name")
        summary["typeName"] = entity.get("typeName")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data-products/detroit-transit-live/evidence/stream-catalog-lineage.json"),
    )
    args = parser.parse_args(argv)

    cloud_key = os.environ.get("CONFLUENT_CLOUD_API_KEY", "").strip()
    cloud_secret = os.environ.get("CONFLUENT_CLOUD_API_SECRET", "").strip()
    if not cloud_key or not cloud_secret:
        print("FAIL: CONFLUENT_CLOUD_API_KEY and CONFLUENT_CLOUD_API_SECRET are required", file=sys.stderr)
        return 2

    cloud_auth = _basic(cloud_key, cloud_secret)
    probes: list[dict[str, Any]] = []

    # Wrong hosts. These are the 404s a Flink or Kafka key produces.
    wrong_hosts = [
        "https://api.confluent.cloud/catalog/v1/search/basic?types=kafka_topic",
        "https://lkc-81owqp7.us-east-1.aws.public.confluent.cloud/catalog/v1/lineage",
        "https://flink.us-east-1.aws.confluent.cloud/catalog/v1/lineage",
    ]
    optional_creds = {
        "kafka_cluster_admin": (
            os.environ.get("KAFKA_API_KEY", "").strip(),
            os.environ.get("KAFKA_API_SECRET", "").strip(),
        ),
        "flink_developer": (
            os.environ.get("FLINK_API_KEY", "").strip(),
            os.environ.get("FLINK_API_SECRET", "").strip(),
        ),
    }
    for label, (key, secret) in optional_creds.items():
        if not key or not secret:
            probes.append({"credential": label, "status": "absent"})
            continue
        auth = _basic(key, secret)
        for url in wrong_hosts:
            status, body = _request(url, auth)
            probes.append(_status_row(label, url, status, body))

    status, clusters = _request(
        f"https://api.confluent.cloud/srcm/v3/clusters?environment={ENV_ID}&page_size=10",
        cloud_auth,
    )
    if status != 200 or not isinstance(clusters, dict) or not clusters.get("data"):
        print(f"FAIL: Schema Registry cluster list HTTP {status}", file=sys.stderr)
        return 1
    cluster = clusters["data"][0]
    sr_id = cluster.get("id")
    spec = cluster.get("spec") or {}
    rest = (spec.get("http_endpoint") or "").rstrip("/")
    catalog = (spec.get("catalog_http_endpoint") or rest).rstrip("/")
    package = spec.get("package")
    if not sr_id or not rest:
        print("FAIL: Schema Registry cluster response missing id or endpoint", file=sys.stderr)
        return 1

    created: dict[str, Any] | None = None
    entity_summaries: list[dict[str, Any]] = []
    try:
        status, created_body = _request(
            "https://api.confluent.cloud/iam/v2/api-keys",
            cloud_auth,
            method="POST",
            body={
                "spec": {
                    "display_name": "detroit-lineage-readback",
                    "description": "Short-lived Schema Registry lineage read. Deleted by stream_catalog_lineage.py.",
                    "owner": {"id": OWNER_SA},
                    "resource": {"id": sr_id, "environment": ENV_ID},
                }
            },
        )
        if status not in (200, 201, 202) or not isinstance(created_body, dict):
            print(f"FAIL: mint Schema Registry key HTTP {status}", file=sys.stderr)
            return 1
        created = created_body
        sr_key = created.get("id") or ""
        sr_secret = ((created.get("spec") or {}).get("secret")) or ""
        if not sr_key or not sr_secret:
            print("FAIL: Schema Registry key response had no id/secret", file=sys.stderr)
            return 1
        print(f"NOTICE: minted short-lived Schema Registry key id={sr_key} (secret not logged)")
        sr_auth = _basic(sr_key, sr_secret)
        subjects = None
        for attempt in range(8):
            code, body = _request(f"{rest}/subjects", sr_auth)
            probes.append(_status_row("schema_registry_minted", f"{rest}/subjects", code, body if code != 200 else "ok"))
            if code == 200:
                subjects = body
                break
            if code not in (401, 403):
                break
            print(f"NOTICE: subject list not authorized yet (attempt {attempt + 1}/8)")
            time.sleep(15)
        if not isinstance(subjects, list):
            print("FAIL: Schema Registry key could not list subjects", file=sys.stderr)
            return 1

        qualified = [
            f"{CLUSTER_ID}:{TOPIC}",
            f"{sr_id}:{CLUSTER_ID}:{TOPIC}",
            f"{SR_ID_HINT}:{CLUSTER_ID}:{TOPIC}",
            f"{CLUSTER_ID}:{RAW_TOPIC}",
            f"{sr_id}:{CLUSTER_ID}:{RAW_TOPIC}",
        ]
        paths = [
            f"{catalog}/catalog/v1/lineage",
            f"{catalog}/catalog/v1/search/basic?types=kafka_topic&query={urllib.parse.quote(TOPIC)}",
        ]
        for qn in qualified:
            paths.append(
                f"{catalog}/catalog/v1/entity/type/kafka_topic/name/{urllib.parse.quote(qn, safe='')}"
            )
        for url in paths:
            code, body = _request(url, sr_auth)
            row = _status_row("schema_registry_minted", url, code, body if code != 200 else "ok")
            probes.append(row)
            if code == 200 and "/entity/" in url:
                summary = _relationship_summary(body)
                if summary is not None:
                    summary["url"] = url
                    entity_summaries.append(summary)
                    print(
                        "ENTITY",
                        summary.get("qualifiedName"),
                        "in",
                        summary.get("inputToProcesses_count"),
                        "out",
                        summary.get("outputFromProcesses_count"),
                    )

        doc = {
            "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "environment_id": ENV_ID,
            "kafka_cluster_id": CLUSTER_ID,
            "schema_registry_id": sr_id,
            "schema_registry_endpoint": rest,
            "catalog_endpoint": catalog,
            "package": package,
            "subject_count": len(subjects),
            "subjects": sorted(subjects),
            "probes": probes,
            "entities": entity_summaries,
            "read_path": (
                "GET {schema_registry}/catalog/v1/entity/type/kafka_topic/name/{qualifiedName} "
                "with a Schema Registry API key. relationshipAttributes.inputToProcesses and "
                "outputFromProcesses are the lineage edges. Kafka and Flink keys are not that scope."
            ),
            "console_url": (
                f"https://confluent.cloud/environments/{ENV_ID}/clusters/{CLUSTER_ID}/stream-lineage"
            ),
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        print(f"PASS: wrote {args.out} package={package} subjects={len(subjects)} entities={len(entity_summaries)}")
        return 0
    finally:
        key_id = (created or {}).get("id") if isinstance(created, dict) else None
        if key_id:
            code, _body = _request(
                f"https://api.confluent.cloud/iam/v2/api-keys/{key_id}",
                cloud_auth,
                method="DELETE",
            )
            print(f"NOTICE: delete short-lived Schema Registry key id={key_id} HTTP {code}")


if __name__ == "__main__":
    raise SystemExit(main())
