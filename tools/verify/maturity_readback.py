#!/usr/bin/env python3
"""Read-only live read-back for the maturity evidence packet (MATURITY_EVIDENCE.md).

Captures, for env/cluster from the terraform-state artifact:
  - per-topic, per-partition watermarks and the newest record timestamp (freshness)
  - up to --sample-size newest decoded payloads per topic (for ODCS conformance)
  - Flink statements in the environment (name, phase, sql_kind, SQL text)
  - Metrics API hourly received/sent records per topic (last 24h)
  - Kafka REST consumer groups, managed connectors
  - Schema Registry / Stream Catalog reachability probes (lineage evidence)

Never produces, commits offsets, creates statements, or prints credentials.
Consumers use assign() (no group join, no commits).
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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SECRET_HINTS = ("secret", "password", "api_key", "apikey", "credential")


def _basic(key: str, secret: str) -> str:
    return "Basic " + base64.b64encode(f"{key}:{secret}".encode()).decode()


def _http(method: str, url: str, auth: str, body: dict | None = None) -> tuple[int, Any]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Authorization": auth, "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, (json.loads(raw) if raw.strip() else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")[:500]
        return exc.code, {"error_body": raw}
    except Exception as exc:  # noqa: BLE001
        return -1, {"error": f"{type(exc).__name__}: {exc}"[:500]}


def _scrub(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _scrub(v) for k, v in obj.items() if not any(h in k.lower() for h in SECRET_HINTS)}
    if isinstance(obj, list):
        return [_scrub(x) for x in obj]
    return obj


def _decode(raw: bytes | None, max_bytes: int) -> dict[str, Any]:
    if raw is None:
        return {"encoding": "null"}
    out: dict[str, Any] = {"bytes": len(raw)}
    body = raw
    if len(raw) > 5 and raw[0] == 0:
        out["sr_schema_id"] = int.from_bytes(raw[1:5], "big")
        body = raw[5:]
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        out["encoding"] = "binary"
        out["b64_prefix"] = base64.b64encode(body[:96]).decode()
        return out
    try:
        out["encoding"] = "json"
        out["json"] = json.loads(text) if len(body) <= max_bytes else None
        if out["json"] is None:
            out["truncated_text"] = text[:max_bytes]
    except json.JSONDecodeError:
        out["encoding"] = "text"
        out["text"] = text[:max_bytes]
    return out


def _iso_ms(ms: int | None) -> str | None:
    if ms is None or ms <= 0:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def read_topics(topics: list[str], bootstrap: str, key: str, secret: str, sample_size: int, tail: int,
                max_bytes: int, now_ms: int) -> tuple[dict, dict]:
    from confluent_kafka import Consumer, TopicPartition

    conf = {
        "bootstrap.servers": bootstrap.replace("SASL_SSL://", ""),
        "security.protocol": "SASL_SSL",
        "sasl.mechanisms": "PLAIN",
        "sasl.username": key,
        "sasl.password": secret,
        "group.id": "maturity-readback-assign-only",
        "enable.auto.commit": False,
        "enable.partition.eof": True,
        "client.id": "maturity-readback",
    }
    consumer = Consumer(conf)
    summary: dict[str, Any] = {}
    samples: dict[str, list] = {}
    try:
        md = consumer.list_topics(timeout=30)
        for topic in topics:
            tmeta = md.topics.get(topic)
            if tmeta is None or tmeta.error is not None:
                summary[topic] = {"error": str(getattr(tmeta, "error", "missing"))}
                continue
            parts = []
            assigns = []
            for pid in sorted(tmeta.partitions):
                try:
                    low, high = consumer.get_watermark_offsets(TopicPartition(topic, pid), timeout=15)
                except Exception as exc:  # noqa: BLE001
                    parts.append({"partition": pid, "error": str(exc)[:300], "retained": 0})
                    continue
                parts.append({"partition": pid, "low": low, "high": high, "retained": max(0, high - low)})
                if high > low:
                    assigns.append(TopicPartition(topic, pid, max(low, high - tail)))
            records: list[dict] = []
            if assigns:
                consumer.assign(assigns)
                remaining = {tp.partition for tp in assigns}
                deadline = time.monotonic() + 30
                while remaining and time.monotonic() < deadline:
                    msg = consumer.poll(1.0)
                    if msg is None:
                        continue
                    if msg.error():
                        if msg.error().code() == -191:  # _PARTITION_EOF
                            remaining.discard(msg.partition())
                        continue
                    _, ts = msg.timestamp()
                    records.append({"partition": msg.partition(), "offset": msg.offset(), "ts_ms": ts,
                                    "key": _decode(msg.key(), 512), "value": _decode(msg.value(), max_bytes)})
                consumer.unassign()
            newest_by_part: dict[int, int] = {}
            for r in records:
                newest_by_part[r["partition"]] = max(newest_by_part.get(r["partition"], 0), r["ts_ms"] or 0)
            for p in parts:
                p["newest_ts"] = _iso_ms(newest_by_part.get(p["partition"]))
            newest = max(newest_by_part.values(), default=0)
            oldest_read = min((r["ts_ms"] for r in records if r["ts_ms"]), default=0)
            summary[topic] = {
                "partitions": len(parts),
                "retained_messages": sum(p["retained"] for p in parts),
                "tail_records_read": len(records),
                "newest_record_ts": _iso_ms(newest),
                "newest_record_age_seconds": round((now_ms - newest) / 1000, 1) if newest else None,
                "oldest_tail_record_ts": _iso_ms(oldest_read),
                "per_partition": parts,
            }
            records.sort(key=lambda r: r["ts_ms"] or 0, reverse=True)
            samples[topic] = records[:sample_size]
    finally:
        consumer.close()
    return summary, samples


def flink_statements(rest: str, org: str, env: str, auth: str) -> tuple[int, list]:
    url = f"{rest.rstrip('/')}/sql/v1/organizations/{org}/environments/{env}/statements?page_size=100"
    out: list = []
    code = 0
    while url:
        code, body = _http("GET", url, auth)
        if code != 200 or not isinstance(body, dict):
            out.append({"http_status": code, "body": body})
            break
        for s in body.get("data", []):
            spec, status, meta = s.get("spec") or {}, s.get("status") or {}, s.get("metadata") or {}
            out.append({
                "name": s.get("name"),
                "created_at": meta.get("created_at"),
                "updated_at": meta.get("updated_at"),
                "compute_pool_id": spec.get("compute_pool_id"),
                "stopped": spec.get("stopped"),
                "phase": status.get("phase"),
                "detail": (status.get("detail") or "")[:500],
                "traits": _scrub(status.get("traits") or {}),
                "latest_offsets_timestamp": status.get("latest_offsets_timestamp"),
                "statement": (spec.get("statement") or "")[:4000],
            })
        nxt = (body.get("metadata") or {}).get("next")
        url = nxt if nxt else None
    return code, out


def metrics(cloud_auth: str, cluster: str, metric: str, start: datetime, end: datetime) -> tuple[int, Any]:
    body = {
        "aggregations": [{"metric": metric}],
        "filter": {"field": "resource.kafka.id", "op": "EQ", "value": cluster},
        "granularity": "PT1H",
        "intervals": [f"{start.strftime('%Y-%m-%dT%H:00:00Z')}/{end.strftime('%Y-%m-%dT%H:00:00Z')}"],
        "group_by": ["metric.topic"],
        "limit": 1000,
    }
    return _http("POST", "https://api.telemetry.confluent.cloud/v2/metrics/cloud/query", cloud_auth, body)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("artifacts/maturity-evidence"))
    ap.add_argument("--sample-size", type=int, default=50)
    ap.add_argument("--tail", type=int, default=40, help="records read from the tail of each partition")
    ap.add_argument("--max-bytes", type=int, default=16384)
    args = ap.parse_args(argv)

    out = args.out
    (out / "samples").mkdir(parents=True, exist_ok=True)
    st = json.loads(args.state.read_text())
    o = {k: (v or {}).get("value") for k, v in (st.get("outputs") or {}).items()}
    env, cluster = o["environment_id"], o["kafka_cluster_id"]
    cloud_auth = _basic(os.environ["CONFLUENT_CLOUD_API_KEY"], os.environ["CONFLUENT_CLOUD_API_SECRET"])
    kafka_auth = _basic(o["cluster_admin_api_key"], o["cluster_admin_api_secret"])
    now = datetime.now(timezone.utc)
    now_ms = int(now.timestamp() * 1000)
    rest = o["kafka_rest_endpoint"].rstrip("/")

    capture = {"captured_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "environment_id": env, "cluster_id": cluster,
               "flink_pool_id": o.get("flink_compute_pool_id"), "github_run_id": os.environ.get("GITHUB_RUN_ID"),
               "github_sha": os.environ.get("GITHUB_SHA")}
    (out / "capture.json").write_text(json.dumps(capture, indent=2) + "\n")

    code, body = _http("GET", f"{rest}/kafka/v3/clusters/{cluster}/topics", kafka_auth)
    topics = sorted(t["topic_name"] for t in (body or {}).get("data", [])) if code == 200 else []
    (out / "topic-list.json").write_text(json.dumps({"http_status": code, "topics": topics}, indent=2) + "\n")

    summary, samples = read_topics(topics, o["kafka_bootstrap_endpoint"], o["cluster_admin_api_key"],
                                   o["cluster_admin_api_secret"], args.sample_size, args.tail, args.max_bytes, now_ms)
    (out / "topics-freshness.json").write_text(json.dumps(summary, indent=2) + "\n")
    for topic, recs in samples.items():
        with (out / "samples" / f"{topic}.jsonl").open("w") as fh:
            for r in recs:
                fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")

    if o.get("flink_api_key") and o.get("flink_rest_endpoint") and o.get("organization_id"):
        fcode, stmts = flink_statements(o["flink_rest_endpoint"], o["organization_id"], env,
                                        _basic(o["flink_api_key"], o["flink_api_secret"]))
    else:
        fcode, stmts = 0, [{"error": "flink outputs missing from state"}]
    (out / "flink-statements.json").write_text(json.dumps({"http_status": fcode, "statements": stmts}, indent=2) + "\n")

    for metric, fname in (("io.confluent.kafka.server/received_records", "metrics-received-records-24h.json"),
                          ("io.confluent.kafka.server/sent_records", "metrics-sent-records-24h.json")):
        mcode, mbody = metrics(cloud_auth, cluster, metric, now - timedelta(hours=24), now + timedelta(hours=1))
        (out / fname).write_text(json.dumps({"http_status": mcode, "metric": metric, "body": mbody}, indent=2) + "\n")

    gcode, gbody = _http("GET", f"{rest}/kafka/v3/clusters/{cluster}/consumer-groups", kafka_auth)
    groups = []
    for g in (gbody or {}).get("data", []) if gcode == 200 else []:
        gid = g.get("consumer_group_id")
        ccode, cbody = _http("GET", f"{rest}/kafka/v3/clusters/{cluster}/consumer-groups/{gid}/consumers", kafka_auth)
        groups.append({"consumer_group_id": gid, "state": g.get("state"), "is_simple": g.get("is_simple"),
                       "consumers": len((cbody or {}).get("data", [])) if ccode == 200 else f"http {ccode}"})
    (out / "consumer-groups.json").write_text(json.dumps({"http_status": gcode, "groups": groups}, indent=2) + "\n")

    ccode, cbody = _http("GET", f"https://api.confluent.cloud/connect/v1/environments/{env}/clusters/{cluster}"
                         "/connectors?expand=status", cloud_auth)
    (out / "connectors.json").write_text(json.dumps({"http_status": ccode, "body": _scrub(cbody)}, indent=2) + "\n")

    scode, sbody = _http("GET", f"https://api.confluent.cloud/srcm/v3/clusters?environment={env}", cloud_auth)
    probes: dict[str, Any] = {"srcm_http_status": scode, "sr_clusters": []}
    for c in (sbody or {}).get("data", []) if scode == 200 else []:
        ep = ((c.get("spec") or {}).get("http_endpoint") or "").rstrip("/")
        entry: dict[str, Any] = {"id": c.get("id"), "http_endpoint": ep, "package": (c.get("spec") or {}).get("package")}
        if ep:
            for label, auth in (("cloud_api_key", cloud_auth), ("cluster_admin_key", kafka_auth)):
                pc, pb = _http("GET", f"{ep}/subjects", auth)
                entry[f"subjects_via_{label}"] = {"http_status": pc, "subjects": pb if pc == 200 else None}
                lc, _ = _http("GET", f"{ep}/catalog/v1/search/basic?types=kafka_topic&limit=50", auth)
                entry[f"catalog_search_via_{label}_http_status"] = lc
        probes["sr_clusters"].append(entry)
    if scode != 200:
        probes["srcm_body"] = sbody
    (out / "schema-registry-lineage-probe.json").write_text(json.dumps(probes, indent=2) + "\n")

    print(json.dumps({"capture": capture,
                      "topics": {t: {k: v for k, v in s.items() if k != "per_partition"} for t, s in summary.items()},
                      "flink": [{"name": s.get("name"), "phase": s.get("phase")} for s in stmts],
                      "consumer_groups": groups,
                      "connectors_http": ccode,
                      "sr_probe": {k: v for k, v in probes.items() if k != "sr_clusters"}}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
