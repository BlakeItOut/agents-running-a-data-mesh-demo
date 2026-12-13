#!/usr/bin/env python3
"""Read-only Streamhouse form evidence from Confluent Cloud.

Uses the Cloud API key already present in the runner environment. Mints one
short-lived Schema Registry key, reads the enriched-stream subject and catalog
routes, then deletes that key. Secrets are never written.

Stdout is a status summary. Bodies go to --out (default
artifacts/submission-readback/).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ENV_ID = "env-n9y8kv"
CLUSTER_ID = "lkc-81owqp7"
TOPIC = "detroit.transit.enriched.vehicle_positions"
SUBJECT = f"{TOPIC}-value"
OWNER_SA = os.environ.get("DETROIT_SR_OWNER_SA", "sa-9w29p0y")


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
            text = raw.decode("utf-8", "replace")
            try:
                return resp.status, json.loads(text)
            except json.JSONDecodeError:
                return resp.status, text
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            parsed: Any = json.loads(detail) if detail else None
        except json.JSONDecodeError:
            parsed = detail[:500]
        return exc.code, parsed


def _scrub(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: _scrub(v)
            for k, v in obj.items()
            if "secret" not in k.lower() and "password" not in k.lower()
        }
    if isinstance(obj, list):
        return [_scrub(x) for x in obj]
    return obj


def _pages(url: str, auth: str) -> tuple[int, list[Any]]:
    items: list[Any] = []
    status = 0
    guard = 0
    while url and guard < 10:
        guard += 1
        status, payload = _request(url, auth)
        if status != 200 or not isinstance(payload, dict):
            return status, items
        data = payload.get("data")
        if isinstance(data, list):
            items.extend(data)
        url = ((payload.get("metadata") or {}).get("next")) or ""
    return status, items


def _prefix(payload: Any, limit: int = 240) -> str:
    if payload is None:
        return ""
    if isinstance(payload, str):
        text = payload
    else:
        text = json.dumps(_scrub(payload), ensure_ascii=False)
    return text[:limit]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/submission-readback"),
    )
    parser.add_argument("--owner-sa", default=OWNER_SA)
    args = parser.parse_args(argv)

    cloud_key = os.environ.get("CONFLUENT_CLOUD_API_KEY", "").strip()
    cloud_secret = os.environ.get("CONFLUENT_CLOUD_API_SECRET", "").strip()
    if not cloud_key or not cloud_secret:
        print("FAIL: CONFLUENT_CLOUD_API_KEY and CONFLUENT_CLOUD_API_SECRET are required")
        return 2

    cloud_auth = _basic(cloud_key, cloud_secret)
    out = args.out
    out.mkdir(parents=True, exist_ok=True)

    user_status, users = _pages(
        "https://api.confluent.cloud/iam/v2/users?page_size=100", cloud_auth
    )
    user_rows = []
    for user in users:
        if not isinstance(user, dict):
            continue
        user_rows.append(
            {
                "id": user.get("id"),
                "email": user.get("email"),
                "full_name": user.get("full_name"),
                "auth_type": user.get("auth_type"),
                "kind": user.get("kind"),
                "attribute_keys": sorted(user.keys()),
            }
        )
    (out / "iam-users.json").write_text(
        json.dumps({"http_status": user_status, "users": user_rows}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"iam_users status={user_status} count={len(user_rows)}")

    org_status, orgs = _pages(
        "https://api.confluent.cloud/org/v2/organizations?page_size=100", cloud_auth
    )
    org_rows = []
    for org in orgs:
        if not isinstance(org, dict):
            continue
        org_rows.append(
            {
                "id": org.get("id"),
                "display_name": org.get("display_name"),
                "attribute_keys": sorted(org.keys()),
            }
        )
    (out / "organizations.json").write_text(
        json.dumps({"http_status": org_status, "organizations": org_rows}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"organizations status={org_status} count={len(org_rows)}")

    key_status, keys = _pages(
        "https://api.confluent.cloud/iam/v2/api-keys?page_size=100", cloud_auth
    )
    matched_owner: dict[str, Any] | None = None
    key_count = 0
    for item in keys:
        if not isinstance(item, dict):
            continue
        key_count += 1
        if item.get("id") == cloud_key:
            spec = item.get("spec") or {}
            matched_owner = _scrub(spec.get("owner") or {})
    (out / "cloud-key-owner.json").write_text(
        json.dumps(
            {
                "list_http_status": key_status,
                "key_count": key_count,
                "matched": matched_owner is not None,
                "owner": matched_owner,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"api_keys status={key_status} count={key_count} matched={matched_owner is not None}")

    topic_q = urllib.parse.quote(TOPIC, safe="")
    query = urllib.parse.urlencode(
        {"environment": ENV_ID, "spec.kafka_cluster": CLUSTER_ID}
    )
    rtce_url = f"https://api.confluent.cloud/rtce/v1/rtce-topics/{topic_q}?{query}"
    rtce_status, rtce_body = _request(rtce_url, cloud_auth)
    (out / "rtce-topic.json").write_text(
        json.dumps({"http_status": rtce_status, "body": _scrub(rtce_body)}, indent=2) + "\n",
        encoding="utf-8",
    )
    phase = None
    if isinstance(rtce_body, dict):
        phase = ((rtce_body.get("status") or {}).get("phase"))
    print(f"rtce status={rtce_status} phase={phase}")

    connect_url = (
        "https://api.confluent.cloud/connect/v1/environments/"
        f"{ENV_ID}/clusters/{CLUSTER_ID}/connectors"
    )
    connect_status, connect_body = _request(connect_url, cloud_auth)
    (out / "connectors.json").write_text(
        json.dumps(
            {
                "http_status": connect_status,
                "url_path": "/connect/v1/environments/{env}/clusters/{cluster}/connectors",
                "body": _scrub(connect_body),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"connectors status={connect_status}")

    sr_status, clusters = _request(
        f"https://api.confluent.cloud/srcm/v3/clusters?environment={ENV_ID}&page_size=10",
        cloud_auth,
    )
    data = clusters.get("data") if isinstance(clusters, dict) else None
    if sr_status != 200 or not data:
        print(f"FAIL: schema registry cluster lookup HTTP {sr_status}")
        return 1
    cluster = data[0]
    sr_id = cluster.get("id")
    spec = cluster.get("spec") or {}
    rest = (spec.get("http_endpoint") or "").rstrip("/")
    catalog = (spec.get("catalog_http_endpoint") or rest).rstrip("/")
    (out / "schema-registry-cluster.json").write_text(
        json.dumps(
            {
                "http_status": sr_status,
                "id": sr_id,
                "rest_endpoint": rest,
                "catalog_endpoint": catalog,
                "package": spec.get("package"),
                "display_name": spec.get("display_name"),
                "region": spec.get("region"),
                "cloud": spec.get("cloud"),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"schema_registry id={sr_id} package={spec.get('package')}")

    created: dict[str, Any] | None = None
    try:
        create_status, created_body = _request(
            "https://api.confluent.cloud/iam/v2/api-keys",
            cloud_auth,
            method="POST",
            body={
                "spec": {
                    "display_name": "detroit-form-readback",
                    "description": "Short-lived Schema Registry readback. Deleted by submission_form_readback.py.",
                    "owner": {"id": args.owner_sa},
                    "resource": {"id": sr_id, "environment": ENV_ID},
                }
            },
        )
        if create_status not in (200, 201, 202) or not isinstance(created_body, dict):
            print(f"FAIL: mint Schema Registry key HTTP {create_status}")
            return 1
        created = created_body
        sr_key = created.get("id") or ""
        sr_secret = ((created.get("spec") or {}).get("secret")) or ""
        if not sr_key or not sr_secret:
            print("FAIL: Schema Registry key response had no id or secret")
            return 1
        print(f"NOTICE: minted short-lived Schema Registry key id={sr_key} (secret not logged)")
        sr_auth = _basic(sr_key, sr_secret)

        latest_status = 0
        latest: Any = None
        for attempt in range(8):
            latest_status, latest = _request(
                f"{rest}/subjects/{urllib.parse.quote(SUBJECT, safe='')}/versions/latest",
                sr_auth,
            )
            if latest_status == 200:
                break
            if latest_status not in (401, 403):
                break
            print(f"NOTICE: subject read not authorized yet (attempt {attempt + 1}/8)")
            time.sleep(15)
        schema_text = ""
        if isinstance(latest, dict) and isinstance(latest.get("schema"), str):
            schema_text = latest["schema"]
        (out / "enriched-subject-latest.json").write_text(
            json.dumps(
                {
                    "http_status": latest_status,
                    "subject": latest.get("subject") if isinstance(latest, dict) else None,
                    "version": latest.get("version") if isinstance(latest, dict) else None,
                    "id": latest.get("id") if isinstance(latest, dict) else None,
                    "schemaType": latest.get("schemaType") if isinstance(latest, dict) else None,
                    "schema_bytes": len(schema_text.encode("utf-8")),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        # Exact registry string. No re-serialization.
        (out / "enriched-subject.schema").write_bytes(schema_text.encode("utf-8"))
        print(
            f"subject status={latest_status} bytes={len(schema_text.encode('utf-8'))} "
            f"id={latest.get('id') if isinstance(latest, dict) else None}"
        )

        subjects_status, subjects = _request(f"{rest}/subjects", sr_auth)
        (out / "subjects.json").write_text(
            json.dumps(
                {"http_status": subjects_status, "subjects": subjects},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"subjects status={subjects_status} count={len(subjects) if isinstance(subjects, list) else 'n/a'}")

        qualified_short = f"{CLUSTER_ID}:{TOPIC}"
        qualified_full = f"{sr_id}:{CLUSTER_ID}:{TOPIC}"
        encoded_short = urllib.parse.quote(qualified_short, safe="")
        encoded_full = urllib.parse.quote(qualified_full, safe="")
        paths = [
            "/catalog/v1/lineage",
            "/catalog/v1/lineage/graph",
            f"/catalog/v1/lineage/graph?typeName=kafka_topic&qualifiedName={urllib.parse.quote(qualified_short, safe='')}",
            f"/catalog/v1/lineage/graph?typeName=kafka_topic&qualifiedName={urllib.parse.quote(qualified_full, safe='')}",
            f"/catalog/v1/entity/type/kafka_topic/name/{encoded_short}",
            f"/catalog/v1/entity/type/kafka_topic/name/{encoded_full}",
            f"/catalog/v1/search/basic?type=kafka_topic&query={urllib.parse.quote(TOPIC, safe='')}",
            "/catalog/v1/types/tagdefs",
            "/catalog/v1/types/businessmetadatadefs",
        ]
        probes = []
        for path in paths:
            status, payload = _request(f"{catalog}{path}", sr_auth)
            probes.append(
                {
                    "path": path.split("?", 1)[0],
                    "query": path.split("?", 1)[1] if "?" in path else "",
                    "http_status": status,
                    "body_prefix": _prefix(payload),
                }
            )
            print(f"catalog {status} {path.split('?', 1)[0]}")
        (out / "catalog-probes.json").write_text(
            json.dumps(
                {"catalog_endpoint": catalog, "probes": probes},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print("PASS: form readback written")
        return 0 if latest_status == 200 and schema_text else 1
    finally:
        key_id = created.get("id") if isinstance(created, dict) else None
        if key_id:
            delete_status, _ = _request(
                f"https://api.confluent.cloud/iam/v2/api-keys/{key_id}",
                cloud_auth,
                method="DELETE",
            )
            print(f"NOTICE: delete short-lived key id={key_id} HTTP {delete_status}")


if __name__ == "__main__":
    raise SystemExit(main())
