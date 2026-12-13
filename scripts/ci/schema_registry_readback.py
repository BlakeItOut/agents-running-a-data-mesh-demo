#!/usr/bin/env python3
"""List Schema Registry subjects for the Detroit mesh and write a redacted export.

Uses the Cloud API key to find the environment Schema Registry cluster, mints a
short-lived Schema Registry API key for an existing service account, reads
subjects, and deletes that key before exiting. Secrets are never written.

Stdout is a subject summary (names, versions, ids, types, compatibility).
The schema bodies go to --out (default artifacts/schema-registry/subjects.json).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ENV_ID = os.environ.get("DETROIT_ENV_ID", "env-n9y8kv")
# Flink statements runner is EnvironmentAdmin in this mesh (terraform state).
DEFAULT_OWNER_SA = os.environ.get("DETROIT_SR_OWNER_SA", "sa-9w29p0y")


def _basic(key: str, secret: str) -> str:
    return base64.b64encode(f"{key}:{secret}".encode()).decode()


def _request(
    url: str,
    auth: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    timeout: int = 60,
) -> Any:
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
    last_error: RuntimeError | None = None
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if not raw:
                    return None
                return json.loads(raw.decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            last_error = RuntimeError(f"{method} {url} -> HTTP {exc.code}: {detail}")
            if exc.code in (401, 403, 429) and attempt < 5:
                print(f"NOTICE: {method} {url} HTTP {exc.code} attempt {attempt + 1}/6")
                time.sleep(10)
                continue
            raise last_error from exc
    raise last_error or RuntimeError(f"{method} {url} failed")


def _parse_schema(schema_text: str, schema_type: str) -> Any:
    if schema_type in {"JSON", "AVRO", "PROTOBUF"} or schema_text[:1] in "[{":
        try:
            return json.loads(schema_text)
        except json.JSONDecodeError:
            return schema_text
    return schema_text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/schema-registry/subjects.json"),
    )
    parser.add_argument("--owner-sa", default=DEFAULT_OWNER_SA)
    args = parser.parse_args(argv)

    cloud_key = os.environ.get("CONFLUENT_CLOUD_API_KEY", "").strip()
    cloud_secret = os.environ.get("CONFLUENT_CLOUD_API_SECRET", "").strip()
    if not cloud_key or not cloud_secret:
        print("FAIL: CONFLUENT_CLOUD_API_KEY and CONFLUENT_CLOUD_API_SECRET are required", file=sys.stderr)
        return 2

    cloud_auth = _basic(cloud_key, cloud_secret)
    # srcm/v3 is the current Schema Registry cluster API (srcm/v2 404s).
    clusters = _request(
        f"https://api.confluent.cloud/srcm/v3/clusters?environment={ENV_ID}&page_size=10",
        cloud_auth,
    )
    data = clusters.get("data") if isinstance(clusters, dict) else None
    if not data:
        print("FAIL: no Schema Registry cluster in", ENV_ID, file=sys.stderr)
        return 1
    cluster = data[0]
    sr_id = cluster.get("id")
    spec = cluster.get("spec") or {}
    rest = (spec.get("http_endpoint") or spec.get("httpEndpoint") or "").rstrip("/")
    catalog = (
        spec.get("catalog_http_endpoint")
        or spec.get("catalogHttpEndpoint")
        or rest
    ).rstrip("/")
    package = spec.get("package") or ""
    if not sr_id or not rest:
        print("FAIL: Schema Registry cluster response missing id or endpoint", file=sys.stderr)
        return 1

    created: dict[str, Any] | None = None
    sr_auth = ""
    try:
        created = _request(
            "https://api.confluent.cloud/iam/v2/api-keys",
            cloud_auth,
            method="POST",
            body={
                "spec": {
                    "display_name": "detroit-schema-readback",
                    "description": "Short-lived Schema Registry readback. Deleted by schema_registry_readback.py.",
                    "owner": {"id": args.owner_sa},
                    "resource": {"id": sr_id, "environment": ENV_ID},
                }
            },
        )
        sr_key = ((created or {}).get("id")) or ""
        sr_secret = (((created or {}).get("spec") or {}).get("secret")) or ""
        if not sr_key or not sr_secret:
            print("FAIL: Schema Registry API key response had no id/secret", file=sys.stderr)
            return 1
        resource = ((created or {}).get("spec") or {}).get("resource") or {}
        print(
            f"NOTICE: minted short-lived Schema Registry key id={sr_key} "
            f"resource={resource.get('id')} (secret not logged)"
        )
        sr_auth = _basic(sr_key, sr_secret)
        subjects = _request(f"{rest}/subjects", sr_auth)
        if not isinstance(subjects, list):
            subjects = []
        global_config = _request(f"{rest}/config", sr_auth)

        exported: list[dict[str, Any]] = []
        for subject in sorted(subjects):
            latest = _request(
                f"{rest}/subjects/{urllib.request.quote(subject, safe='')}/versions/latest",
                sr_auth,
            )
            try:
                config = _request(
                    f"{rest}/config/{urllib.request.quote(subject, safe='')}",
                    sr_auth,
                )
            except RuntimeError as exc:
                config = {"error": str(exc)}
            schema_type = (latest or {}).get("schemaType") or "AVRO"
            schema_text = (latest or {}).get("schema") or ""
            exported.append(
                {
                    "subject": subject,
                    "version": (latest or {}).get("version"),
                    "id": (latest or {}).get("id"),
                    "schemaType": schema_type,
                    "compatibility": (config or {}).get("compatibilityLevel")
                    if isinstance(config, dict)
                    else None,
                    "schema": _parse_schema(schema_text, schema_type),
                }
            )
            print(
                f"SUBJECT {subject} version={exported[-1]['version']} "
                f"id={exported[-1]['id']} type={schema_type} "
                f"compatibility={exported[-1]['compatibility']}"
            )

        def _catalog_list(path: str) -> Any:
            try:
                return _request(f"{catalog}{path}", sr_auth)
            except RuntimeError as exc:
                return {"error": str(exc)}

        tags = _catalog_list("/catalog/v1/types/tagdefs")
        business = _catalog_list("/catalog/v1/types/businessmetadatadefs")

        # Drop the key secret if the create response was ever copied.
        cluster_out = {
            "id": sr_id,
            "rest_endpoint": rest,
            "catalog_endpoint": catalog,
            "package": package,
            "environment_id": ENV_ID,
            "display_name": spec.get("display_name"),
            "region": spec.get("region"),
            "cloud": spec.get("cloud"),
        }
        doc = {
            "cluster": cluster_out,
            "global_compatibility": (global_config or {}).get("compatibilityLevel")
            if isinstance(global_config, dict)
            else None,
            "subject_count": len(exported),
            "subjects": exported,
            "tagdefs": tags,
            "business_metadata_defs": business,
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        print(f"PASS: wrote {args.out} subjects={len(exported)} package={package} sr={sr_id}")
        return 0
    finally:
        key_id = (created or {}).get("id") if isinstance(created, dict) else None
        if key_id:
            try:
                _request(
                    f"https://api.confluent.cloud/iam/v2/api-keys/{key_id}",
                    cloud_auth,
                    method="DELETE",
                )
                print(f"NOTICE: deleted short-lived Schema Registry key id={key_id}")
            except RuntimeError as exc:
                print(f"WARN: failed to delete short-lived key id={key_id}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
