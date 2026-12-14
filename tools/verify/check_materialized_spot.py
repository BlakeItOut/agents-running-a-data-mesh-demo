#!/usr/bin/env python3
"""Spot-check mesh claims by querying materialized tables.

Lightning Tables are the current-state surface. Iceberg is the record once
Tableflow is live. This tool does not read Flink statement status, workflow
logs, or broker offsets. Row counts are computed from the rows a table query
returns. Lightning SQL has no COUNT, MAX, or JOIN, so aggregates happen here,
and a result that hits the row cap fails closed.

Live queries need Confluent Cloud API credentials. Without them the process
prints SKIP and exits 0 after the caller has already run the fixture tests.
Set MATERIALIZED_SPOT_REQUIRE_LIVE=1 to fail instead of skipping.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = ROOT / "schemas" / "registry"

ENRICHED_TOPIC = "detroit.transit.enriched.vehicle_positions"
INSIGHTS_TOPIC = "detroit.transit.insights"
RAW_TOPIC = "detroit.transit.raw.vehicle_positions"

ENRICHED_SUBJECT = "detroit.transit.enriched.vehicle_positions-value"
INSIGHTS_SUBJECT = "detroit.transit.insights-value"
RAW_SUBJECT = "detroit.transit.raw.vehicle_positions-value"

ENV_ID_DEFAULT = "env-n9y8kv"
CLUSTER_ID_DEFAULT = "lkc-81owqp7"
LIGHTNING_URLS = (
    "https://sql.us-east-1.aws.confluent.cloud/query/v1",
    "https://sql.us-east-1.aws.confluent.cloud/query/v1alpha1",
)

MAX_RESULT_ROWS = 5000
FRESHNESS_LAG_SECONDS = 900
COUNT_ABS_TOLERANCE = 2
COUNT_REL_TOLERANCE = 0.05

VEHICLE_SIGNALS = frozenset({"headway_gap", "bunching", "steady"})
ALERT_SIGNAL = "service_summary"
ENRICHED_TIME_FIELDS = ("event_ts", "enriched_ts", "feed_timestamp", "ingest_ts")
RAW_TIME_FIELDS = ("feed_timestamp", "ingest_ts", "timestamp", "event_ts")
METADATA_PREFIXES = ("$$", "cflt_metadata_")

NUMERIC_TYPES = frozenset({"int", "integer", "long", "float", "double", "number"})


@dataclass
class FieldSpec:
    types: frozenset[str]
    nullable: bool
    required: bool


@dataclass
class QueryBatch:
    topic: str
    backend: str
    rows: list[dict] = field(default_factory=list)
    truncated: bool = False
    snapshot_count: int | None = None
    schema_fields: list[str] | None = None
    error: str | None = None

    def row_count(self) -> int | None:
        if self.error:
            return None
        if self.truncated:
            return None
        if self.rows:
            return len(self.rows)
        if self.snapshot_count is not None:
            return self.snapshot_count
        return 0


@dataclass
class Report:
    ok: bool
    failures: list[str]
    summary: dict


def _lower_keys(row: Mapping) -> dict:
    return {str(key).lower(): value for key, value in row.items()}


def rows_from_lightning_payload(payload: Mapping, max_rows: int = MAX_RESULT_ROWS) -> tuple[list[dict], bool]:
    """Turn a Lightning query JSON body into row dicts.

    Column names are lowercased. Values stay as the API sent them, including
    the string-encoded numbers the JSON result format uses. A payload with no
    inline ``data`` array is truncated: the count cannot be proven.
    """
    result = payload.get("result") if isinstance(payload.get("result"), Mapping) else payload
    if not isinstance(result, Mapping):
        return [], True
    data = result.get("data")
    if not isinstance(data, list):
        return [], True
    columns = []
    schema = result.get("schema")
    if isinstance(schema, Mapping):
        raw_columns = schema.get("columns") or []
        if isinstance(raw_columns, list):
            columns = [str(col.get("name", "")).lower() for col in raw_columns if isinstance(col, Mapping)]
    rows: list[dict] = []
    for record in data:
        if isinstance(record, Mapping):
            rows.append(_lower_keys(record))
        elif isinstance(record, list):
            rows.append(
                {columns[index]: record[index] for index in range(min(len(columns), len(record)))}
            )
    truncated = len(rows) >= max_rows or bool(result.get("truncated"))
    return rows, truncated


def parse_time(value: object) -> float | None:
    """Epoch seconds. Millisecond integers and ISO-8601 strings are accepted."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text or text.lower() == "null":
            return None
        try:
            number = float(text)
        except ValueError:
            iso = text.replace("Z", "+00:00")
            try:
                parsed = datetime.fromisoformat(iso)
            except ValueError:
                return None
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.timestamp()
    else:
        return None
    absolute = abs(number)
    if absolute >= 1e12:
        return number / 1000.0
    if absolute >= 1e9:
        return number
    return None


def newest(rows: list[dict], fields: tuple[str, ...]) -> float | None:
    found: list[float] = []
    for row in rows:
        for name in fields:
            stamp = parse_time(row.get(name))
            if stamp is not None:
                found.append(stamp)
                break
    if not found:
        return None
    return max(found)


def _nonempty(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, str) and value.strip().lower() in {"", "null"}:
        return False
    return True


def distinct_vehicle_ids(rows: list[dict]) -> int:
    found = set()
    for row in rows:
        vehicle_id = row.get("vehicle_id")
        if _nonempty(vehicle_id):
            found.add(str(vehicle_id))
    return len(found)


def insight_class_counts(rows: list[dict]) -> dict[str, int]:
    alerts = 0
    vehicle_class = 0
    for row in rows:
        signal = str(row.get("signal") or "").strip().lower()
        kind = str(row.get("kind") or "").strip().lower()
        if signal == ALERT_SIGNAL or kind == ALERT_SIGNAL:
            alerts += 1
            continue
        if signal in VEHICLE_SIGNALS or kind in VEHICLE_SIGNALS or _nonempty(row.get("vehicle_count")):
            vehicle_class += 1
    return {"rows": len(rows), "alerts": alerts, "vehicle_class": vehicle_class}


def _is_metadata(name: str) -> bool:
    return name.startswith(METADATA_PREFIXES)


def _avro_spec(type_expr: object) -> FieldSpec:
    nullable = False
    types: set[str] = set()
    items = type_expr if isinstance(type_expr, list) else [type_expr]
    for item in items:
        if item == "null":
            nullable = True
        elif isinstance(item, str):
            types.add(item)
        elif isinstance(item, Mapping):
            types.add(str(item.get("type") or "record"))
    return FieldSpec(types=frozenset(types or {"string"}), nullable=nullable, required=not nullable)


def _json_types(spec: Mapping) -> FieldSpec:
    nullable = False
    types: set[str] = set()
    if "oneOf" in spec or "anyOf" in spec:
        for branch in list(spec.get("oneOf") or []) + list(spec.get("anyOf") or []):
            if not isinstance(branch, Mapping):
                continue
            branch_type = branch.get("type")
            if branch_type == "null":
                nullable = True
            elif isinstance(branch_type, str):
                types.add(branch_type)
    branch_type = spec.get("type")
    if branch_type == "null":
        nullable = True
    elif isinstance(branch_type, str):
        types.add(branch_type)
    elif isinstance(branch_type, list):
        for item in branch_type:
            if item == "null":
                nullable = True
            elif isinstance(item, str):
                types.add(item)
    required_default = False
    return FieldSpec(types=frozenset(types or {"string"}), nullable=nullable, required=required_default)


def schema_fields(schema_doc: Mapping) -> dict[str, FieldSpec]:
    if schema_doc.get("type") == "record" and isinstance(schema_doc.get("fields"), list):
        fields: dict[str, FieldSpec] = {}
        for entry in schema_doc["fields"]:
            if isinstance(entry, Mapping) and entry.get("name"):
                fields[str(entry["name"])] = _avro_spec(entry.get("type"))
        return fields
    properties = schema_doc.get("properties")
    if not isinstance(properties, Mapping):
        return {}
    required = {str(name) for name in schema_doc.get("required") or []}
    fields = {}
    for name, spec in properties.items():
        if not isinstance(spec, Mapping):
            continue
        parsed = _json_types(spec)
        parsed.required = str(name) in required
        if parsed.required:
            parsed.nullable = False
        fields[str(name)] = parsed
    return fields


def _number_like(value: object) -> bool:
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        try:
            float(value.strip())
        except ValueError:
            return False
        return True
    return False


def _is_null(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower() == "null")


def value_matches(value: object, spec: FieldSpec) -> bool:
    """Lightning JSON encodes every value as a string. Numeric strings still match numeric fields."""
    if _is_null(value):
        return spec.nullable
    if isinstance(value, bool) or (isinstance(value, str) and value.strip().lower() in {"true", "false"}):
        if "boolean" in spec.types:
            return True
    if spec.types & NUMERIC_TYPES and _number_like(value):
        return True
    if "string" in spec.types and isinstance(value, str):
        return True
    if "bytes" in spec.types and isinstance(value, (str, bytes)):
        return True
    return False


def schema_conformance_failures(
    rows: list[dict],
    schema_doc: Mapping,
    *,
    identity: tuple[str, ...] = (),
    label: str,
) -> list[str]:
    """Row fields must match the subject schema. Empty input cannot conform."""
    if not rows:
        return [f"SCHEMA_EMPTY: {label} returned no rows to check against the subject"]
    fields = schema_fields(schema_doc)
    if not fields:
        return [f"SCHEMA_UNREADABLE: {label} schema has no fields"]
    failures: list[str] = []
    unknown: set[str] = set()
    type_errors: set[str] = set()
    missing_required: set[str] = set()
    missing_identity = 0
    for row in rows:
        lowered = _lower_keys(row)
        present = {key for key in lowered if not _is_metadata(key)}
        for name in present:
            if name not in fields:
                unknown.add(name)
                continue
            if _is_null(lowered[name]):
                if not fields[name].nullable:
                    missing_required.add(name)
                continue
            if not value_matches(lowered[name], fields[name]):
                type_errors.add(name)
        for name, spec in fields.items():
            if spec.required and not _nonempty(lowered.get(name)):
                missing_required.add(name)
        if identity and not any(_nonempty(lowered.get(name)) for name in identity):
            missing_identity += 1
    if unknown:
        failures.append(
            f"SCHEMA_UNKNOWN_FIELD: {label} columns not in the subject: {', '.join(sorted(unknown))}"
        )
    if type_errors:
        failures.append(
            f"SCHEMA_TYPE: {label} values do not match the subject type: {', '.join(sorted(type_errors))}"
        )
    if missing_required:
        failures.append(
            f"SCHEMA_REQUIRED: {label} is missing required fields: {', '.join(sorted(missing_required))}"
        )
    if missing_identity:
        joined = " or ".join(identity)
        failures.append(f"SCHEMA_IDENTITY: {label} has {missing_identity} rows without {joined}")
    return failures


def schema_field_set_failures(actual: list[str], schema_doc: Mapping, label: str) -> list[str]:
    """Compare an Iceberg table's field names to the subject, without row values."""
    expected = set(schema_fields(schema_doc))
    got = {name.lower() for name in actual if not _is_metadata(name.lower())}
    if not got:
        return [f"SCHEMA_EMPTY: {label} Iceberg schema listed no fields"]
    missing = expected - got
    extra = got - expected
    failures = []
    if missing:
        failures.append(
            f"SCHEMA_FIELDS: {label} Iceberg schema is missing subject fields: {', '.join(sorted(missing))}"
        )
    if extra:
        failures.append(
            f"SCHEMA_UNKNOWN_FIELD: {label} Iceberg schema has columns not in the subject: {', '.join(sorted(extra))}"
        )
    return failures


def count_parity_failures(enriched_count: int, raw_count: int) -> list[str]:
    gap = abs(enriched_count - raw_count)
    baseline = max(raw_count, 1)
    if gap <= COUNT_ABS_TOLERANCE or (gap / baseline) <= COUNT_REL_TOLERANCE:
        return []
    return [
        f"COUNT: enriched rows {enriched_count} vs raw rows {raw_count} "
        f"(gap {gap} exceeds {COUNT_ABS_TOLERANCE} rows and {COUNT_REL_TOLERANCE:.0%} of raw)"
    ]


def freshness_failures(enriched_rows: list[dict], raw_rows: list[dict]) -> list[str]:
    enriched_at = newest(enriched_rows, ENRICHED_TIME_FIELDS)
    raw_at = newest(raw_rows, RAW_TIME_FIELDS)
    if enriched_at is None or raw_at is None:
        return ["FRESHNESS: enriched or raw rows have no event_ts, feed_timestamp, or ingest_ts"]
    lag = raw_at - enriched_at
    if lag > FRESHNESS_LAG_SECONDS:
        return [
            f"FRESHNESS: enriched table is {int(lag)}s behind the raw topic "
            f"(limit {FRESHNESS_LAG_SECONDS}s)"
        ]
    return []


def batch_from_iceberg_metadata(topic: str, metadata: Mapping) -> QueryBatch:
    """Read an Iceberg metadata document. Snapshot total-records is the count."""
    schemas = metadata.get("schemas") if isinstance(metadata.get("schemas"), list) else []
    current_id = metadata.get("current-schema-id")
    chosen = None
    for entry in schemas:
        if isinstance(entry, Mapping) and entry.get("schema-id") == current_id:
            chosen = entry
            break
    if chosen is None and schemas and isinstance(schemas[-1], Mapping):
        chosen = schemas[-1]
    names: list[str] = []
    if isinstance(chosen, Mapping):
        for column in chosen.get("fields") or []:
            if isinstance(column, Mapping) and column.get("name"):
                names.append(str(column["name"]))
    snapshot_count = None
    snapshots = metadata.get("snapshots") if isinstance(metadata.get("snapshots"), list) else []
    if snapshots and isinstance(snapshots[-1], Mapping):
        summary = snapshots[-1].get("summary")
        if isinstance(summary, Mapping) and summary.get("total-records") is not None:
            snapshot_count = int(summary["total-records"])
    return QueryBatch(
        topic=topic,
        backend="iceberg-snapshot",
        schema_fields=names,
        snapshot_count=snapshot_count,
    )


def classify_query_error(label: str, topic: str, error: str) -> str:
    """Name a retract-changelog rejection. Do not treat the Messages view as a table query."""
    text = error.lower()
    if "changelog" in text and "retract" in text:
        return (
            "CHANGELOG_MODE: "
            f"{topic} is materialized with changelog mode retract. "
            "Lightning Tables and Tableflow accept only append or upsert. "
            "The topic Messages view is not this check. "
            "Evolve flink/sql/03_enrich_vehicle_positions.sql to "
            "PRIMARY KEY (`key`) NOT ENFORCED and changelog.mode=upsert "
            "with the Transit Live owners. "
            f"Query error: {error[:300]}"
        )
    return f"QUERY: {label} {topic}: {error}"


def evaluate(
    *,
    enriched: QueryBatch,
    raw: QueryBatch,
    insights: QueryBatch,
    enriched_schema: Mapping,
    insights_schema: Mapping,
    expect_vehicles: int | None = None,
    expect_alerts: int | None = None,
) -> Report:
    """Judge one pair of table queries. ``raw`` is the baseline topic read."""
    failures: list[str] = []
    summary: dict = {
        "enriched_backend": enriched.backend,
        "raw_backend": raw.backend,
        "insights_backend": insights.backend,
    }

    for batch, label in ((enriched, "enriched"), (insights, "insights"), (raw, "raw")):
        if batch.error:
            failures.append(classify_query_error(label, batch.topic, batch.error))
            summary[f"{label}_error"] = batch.error

    enriched_count = enriched.row_count()
    raw_count = raw.row_count()
    summary["enriched_rows"] = enriched_count
    summary["raw_rows"] = raw_count
    summary["enriched_distinct_vehicles"] = distinct_vehicle_ids(enriched.rows) if enriched.rows else None

    if enriched.truncated:
        failures.append(
            f"COUNT: enriched query hit the {MAX_RESULT_ROWS}-row cap; refusing a partial count"
        )
    if raw.truncated:
        failures.append(
            f"COUNT: raw query hit the {MAX_RESULT_ROWS}-row cap; refusing a partial count"
        )
    if enriched_count is not None and raw_count is not None and not enriched.error and not raw.error:
        if enriched_count == 0 or raw_count == 0:
            failures.append(
                f"COUNT: enriched rows {enriched_count}, raw rows {raw_count}; both sides need rows"
            )
        else:
            failures.extend(count_parity_failures(enriched_count, raw_count))
        if enriched.rows and raw.rows:
            failures.extend(freshness_failures(enriched.rows, raw.rows))
            summary["enriched_newest"] = newest(enriched.rows, ENRICHED_TIME_FIELDS)
            summary["raw_newest"] = newest(raw.rows, RAW_TIME_FIELDS)
        elif enriched.snapshot_count is not None and not enriched.rows:
            failures.append(
                "FRESHNESS: Iceberg snapshot has a record count and no row timestamps to compare with raw"
            )

    if expect_vehicles is not None and enriched_count is not None and enriched_count != expect_vehicles:
        failures.append(
            f"CLAIM_VEHICLES: enriched table has {enriched_count} rows; the claim says {expect_vehicles}"
        )

    if insights.truncated:
        failures.append(
            f"INSIGHTS: query hit the {MAX_RESULT_ROWS}-row cap; refusing a partial alert count"
        )
    elif insights.error:
        pass
    elif insights.rows:
        counts = insight_class_counts(insights.rows)
        summary["insights_rows"] = counts["rows"]
        summary["insights_vehicle_class"] = counts["vehicle_class"]
        summary["insights_alerts"] = counts["alerts"]
        if counts["rows"] == 0:
            failures.append("INSIGHTS: materialized insights table returned no rows")
        elif counts["vehicle_class"] == 0 and counts["alerts"] == 0:
            failures.append(
                "INSIGHTS: no vehicle-window rows (steady, headway_gap, bunching, vehicle_count) "
                "and no service_summary alert rows"
            )
        if expect_alerts is not None and counts["alerts"] != expect_alerts:
            failures.append(
                f"CLAIM_ALERTS: insights table has {counts['alerts']} service_summary rows; "
                f"the claim says {expect_alerts}"
            )
    elif insights.snapshot_count == 0 or (insights.snapshot_count is None and not insights.schema_fields):
        failures.append("INSIGHTS: materialized insights table returned no rows")
    else:
        failures.append(
            "INSIGHTS: Iceberg snapshot has no row values, so the 96-vehicle / 2-alert class "
            "cannot be read. Query the table or pass row JSON."
        )

    if enriched.rows:
        failures.extend(
            schema_conformance_failures(
                enriched.rows,
                enriched_schema,
                identity=("vehicle_id",),
                label="enriched",
            )
        )
    elif enriched.schema_fields is not None and not enriched.error:
        failures.extend(schema_field_set_failures(enriched.schema_fields, enriched_schema, "enriched"))
    if insights.rows:
        failures.extend(
            schema_conformance_failures(
                insights.rows,
                insights_schema,
                identity=("kind", "signal"),
                label="insights",
            )
        )
    elif insights.schema_fields is not None and not insights.error:
        failures.extend(schema_field_set_failures(insights.schema_fields, insights_schema, "insights"))

    summary["failures"] = len(failures)
    return Report(ok=not failures, failures=failures, summary=summary)


def load_committed_schema(subject: str) -> dict:
    mapping = {
        ENRICHED_SUBJECT: SCHEMA_DIR / "enriched-vehicle-positions.avsc",
        INSIGHTS_SUBJECT: SCHEMA_DIR / "insights.schema.json",
        RAW_SUBJECT: SCHEMA_DIR / "raw-vehicle-positions.schema.json",
    }
    path = mapping[subject]
    return json.loads(path.read_text(encoding="utf-8"))


def _basic_header(key: str, secret: str) -> str:
    token = base64.b64encode(f"{key}:{secret}".encode()).decode()
    return f"Basic {token}"


Opener = Callable[[str, bytes, dict[str, str]], tuple[int, bytes]]


def urllib_opener(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def query_lightning(
    topic: str,
    *,
    api_key: str,
    api_secret: str,
    env_id: str,
    cluster_id: str,
    opener: Opener = urllib_opener,
    max_rows: int = MAX_RESULT_ROWS,
) -> QueryBatch:
    sql = "SELECT * FROM `" + topic.replace("`", "") + "`"
    payload = json.dumps(
        {
            "catalog_name": env_id,
            "database_name": cluster_id,
            "query": sql,
            "options": {"max_result_rows": max_rows, "result_format": "JSON"},
        }
    ).encode()
    headers = {
        "Content-Type": "application/json",
        "Authorization": _basic_header(api_key, api_secret),
    }
    last_status = 0
    last_body = b""
    for url in LIGHTNING_URLS:
        status, body = opener(url, payload, headers)
        last_status, last_body = status, body
        if status == 404:
            continue
        break
    else:
        status, body = last_status, last_body
    if status == 202:
        return QueryBatch(
            topic=topic,
            backend="lightning",
            error="Lightning query was accepted asynchronously; an inline row set is required to prove a count",
        )
    if status != 200:
        detail = body.decode("utf-8", "replace")[:300].replace("\n", " ")
        return QueryBatch(
            topic=topic,
            backend="lightning",
            error=f"Lightning POST HTTP {status}: {detail}",
        )
    try:
        parsed = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as err:
        return QueryBatch(topic=topic, backend="lightning", error=f"Lightning response was not JSON: {err}")
    if not isinstance(parsed, Mapping):
        return QueryBatch(topic=topic, backend="lightning", error="Lightning response was not an object")
    rows, truncated = rows_from_lightning_payload(parsed, max_rows=max_rows)
    hint = json.dumps(parsed)[:240].lower()
    if not rows and ("not found" in hint or "does not exist" in hint or "unknown table" in hint):
        return QueryBatch(
            topic=topic,
            backend="lightning",
            error="Lightning query returned no table. The topic is not a Lightning Table.",
        )
    return QueryBatch(topic=topic, backend="lightning", rows=rows, truncated=truncated)


def fetch_schema_registry(
    subject: str,
    *,
    endpoint: str,
    api_key: str,
    api_secret: str,
    opener: Opener | None = None,
) -> tuple[dict | None, str | None]:
    """GET the latest subject. Returns (schema, error)."""
    url = endpoint.rstrip("/") + "/subjects/" + urllib.request.quote(subject, safe="") + "/versions/latest"
    headers = {"Authorization": _basic_header(api_key, api_secret)}

    def _open(target: str, body: bytes, hdrs: dict[str, str]) -> tuple[int, bytes]:
        request = urllib.request.Request(target, headers=hdrs, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    status, body = (opener or _open)(url, b"", headers)
    if status != 200:
        detail = body.decode("utf-8", "replace")[:300].replace("\n", " ")
        return None, f"Schema Registry GET {subject} HTTP {status}: {detail}"
    try:
        parsed = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as err:
        return None, f"Schema Registry response was not JSON: {err}"
    schema_text = parsed.get("schema") if isinstance(parsed, Mapping) else None
    if not isinstance(schema_text, str):
        return None, f"Schema Registry subject {subject} had no schema string"
    try:
        document = json.loads(schema_text)
    except json.JSONDecodeError as err:
        return None, f"Schema Registry subject {subject} schema was not JSON: {err}"
    if not isinstance(document, Mapping):
        return None, f"Schema Registry subject {subject} schema was not an object"
    return dict(document), None


def subject_drift(committed: Mapping, live: Mapping, label: str) -> list[str]:
    committed_names = set(schema_fields(committed))
    live_names = set(schema_fields(live))
    if committed_names == live_names:
        return []
    missing = committed_names - live_names
    extra = live_names - committed_names
    parts = []
    if missing:
        parts.append("missing " + ", ".join(sorted(missing)))
    if extra:
        parts.append("extra " + ", ".join(sorted(extra)))
    return [f"SCHEMA_SUBJECT_DRIFT: {label} registered subject fields differ from the repo schema ({'; '.join(parts)})"]


def _raw_table_missing(error: str | None) -> bool:
    if not error:
        return False
    text = error.lower()
    return (
        "not a lightning table" in text
        or "not found" in text
        or "does not exist" in text
        or "unknown table" in text
    )


def missing_live_credentials() -> list[str]:
    missing = []
    if not os.environ.get("CONFLUENT_CLOUD_API_KEY"):
        missing.append("CONFLUENT_CLOUD_API_KEY")
    if not os.environ.get("CONFLUENT_CLOUD_API_SECRET"):
        missing.append("CONFLUENT_CLOUD_API_SECRET")
    return missing


def iceberg_block_reason() -> str | None:
    """None when an Iceberg query can be attempted."""
    if os.environ.get("SPOTCHECK_ICEBERG_METADATA"):
        return None
    missing = []
    if not os.environ.get("AWS_ACCESS_KEY_ID"):
        missing.append("AWS_ACCESS_KEY_ID")
    if not os.environ.get("AWS_SECRET_ACCESS_KEY"):
        missing.append("AWS_SECRET_ACCESS_KEY")
    if not os.environ.get("TABLEFLOW_ICEBERG_BUCKET") and not os.environ.get("TABLEFLOW_TABLE_PATHS"):
        missing.append("TABLEFLOW_ICEBERG_BUCKET or TABLEFLOW_TABLE_PATHS")
    if missing:
        return (
            "Iceberg record is not queried. Missing "
            + ", ".join(missing)
            + ". The bucket is aws_s3_bucket.tableflow_iceberg in AWS us-east-1 "
            "(name detroit-transit-tableflow-<account id>). "
            "TABLEFLOW_TABLE_PATHS is the terraform output tableflow_iceberg_table_paths "
            "after apply. Supply AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY as GitHub "
            "Actions secrets and as environment variables. Do not invent a bucket or role."
        )
    if not _aws_cli_exists():
        return (
            "Iceberg record is not queried. AWS credentials are set but the aws CLI is not "
            "on PATH, so the check cannot list the Tableflow prefix and read Iceberg metadata."
        )
    return None


def _aws_cli_exists() -> bool:
    from shutil import which

    return which("aws") is not None


def read_kafka_topic_json(topic: str, max_rows: int = MAX_RESULT_ROWS) -> QueryBatch:
    """Bounded read of a JSON topic. Used only for the raw baseline, which is not a table."""
    bootstrap = os.environ.get("BOOTSTRAP_SERVERS", "")
    key = os.environ.get("KAFKA_API_KEY", "")
    secret = os.environ.get("KAFKA_API_SECRET", "")
    if not bootstrap or not key or not secret:
        return QueryBatch(
            topic=topic,
            backend="kafka-topic",
            error=(
                f"{topic} is not a Lightning Table and is not an Iceberg topic. "
                "The enriched-vs-raw check needs raw rows. Set BOOTSTRAP_SERVERS, "
                "KAFKA_API_KEY, and KAFKA_API_SECRET (cluster admin key from terraform output, "
                "not the Cloud API key) so the raw topic can be read. Broker offsets and "
                "Flink statement status are not this check."
            ),
        )
    try:
        from confluent_kafka import Consumer, TopicPartition
    except ImportError:
        return QueryBatch(
            topic=topic,
            backend="kafka-topic",
            error=(
                "confluent-kafka is not installed. The raw topic is not materialized. "
                "Install confluent-kafka to read it, or materialize it and query the table."
            ),
        )
    consumer = Consumer(
        {
            "bootstrap.servers": bootstrap,
            "security.protocol": "SASL_SSL",
            "sasl.mechanism": "PLAIN",
            "sasl.username": key,
            "sasl.password": secret,
            "group.id": "materialized-spot-check",
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
        }
    )
    rows: list[dict] = []
    truncated = False
    try:
        metadata = consumer.list_topics(topic, timeout=20)
        topic_meta = metadata.topics.get(topic)
        if topic_meta is None or topic_meta.error is not None:
            return QueryBatch(topic=topic, backend="kafka-topic", error=f"Kafka metadata has no topic {topic}")
        assignments = [TopicPartition(topic, partition) for partition in sorted(topic_meta.partitions)]
        consumer.assign(assignments)
        empty = 0
        while len(rows) < max_rows and empty < 20:
            message = consumer.poll(1.0)
            if message is None:
                empty += 1
                continue
            empty = 0
            if message.error():
                continue
            payload = message.value()
            if not payload:
                continue
            try:
                parsed = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(parsed, dict):
                rows.append(_lower_keys(parsed))
        truncated = len(rows) >= max_rows
    finally:
        consumer.close()
    return QueryBatch(topic=topic, backend="kafka-topic", rows=rows, truncated=truncated)


def _print_report(title: str, report: Report) -> None:
    print(title)
    for key in (
        "enriched_rows",
        "raw_rows",
        "enriched_distinct_vehicles",
        "insights_rows",
        "insights_vehicle_class",
        "insights_alerts",
    ):
        if key in report.summary and report.summary[key] is not None:
            print(f"  {key}={report.summary[key]}")
    for failure in report.failures:
        print(f"FAIL: {failure}")
    if report.ok:
        print("PASS: table query matched the claim checks")


def run_live(args: argparse.Namespace) -> int:
    missing = missing_live_credentials()
    require = os.environ.get("MATERIALIZED_SPOT_REQUIRE_LIVE") == "1" or args.require_live
    if missing:
        detail = (
            "live materialized-table query (set "
            + " and ".join(missing)
            + "; Cloud API keys, not cluster keys)"
        )
        if require:
            print(f"FAIL: {detail}")
            return 1
        print(f"SKIP: {detail}")
        return 0

    api_key = os.environ["CONFLUENT_CLOUD_API_KEY"]
    api_secret = os.environ["CONFLUENT_CLOUD_API_SECRET"]
    env_id = os.environ.get("KAFKA_ENV_ID") or os.environ.get("LIGHTNING_ENV_ID") or ENV_ID_DEFAULT
    cluster_id = os.environ.get("KAFKA_CLUSTER_ID") or os.environ.get("LIGHTNING_CLUSTER_ID") or CLUSTER_ID_DEFAULT
    backend = args.backend

    iceberg_reason = iceberg_block_reason() if backend in {"auto", "iceberg"} else None
    if backend == "iceberg" and iceberg_reason:
        print(f"FAIL: {iceberg_reason}")
        return 1

    use_lightning = backend in {"auto", "lightning"}
    if not use_lightning:
        print("FAIL: iceberg row query is not configured; Lightning was not selected")
        return 1

    enriched = query_lightning(
        ENRICHED_TOPIC,
        api_key=api_key,
        api_secret=api_secret,
        env_id=env_id,
        cluster_id=cluster_id,
    )
    insights = query_lightning(
        INSIGHTS_TOPIC,
        api_key=api_key,
        api_secret=api_secret,
        env_id=env_id,
        cluster_id=cluster_id,
    )
    raw = query_lightning(
        RAW_TOPIC,
        api_key=api_key,
        api_secret=api_secret,
        env_id=env_id,
        cluster_id=cluster_id,
    )
    if _raw_table_missing(raw.error):
        raw = read_kafka_topic_json(RAW_TOPIC)

    enriched_schema = load_committed_schema(ENRICHED_SUBJECT)
    insights_schema = load_committed_schema(INSIGHTS_SUBJECT)
    schema_failures: list[str] = []
    sr_key = os.environ.get("SCHEMA_REGISTRY_API_KEY", "")
    sr_secret = os.environ.get("SCHEMA_REGISTRY_API_SECRET", "")
    sr_endpoint = os.environ.get("SCHEMA_REGISTRY_ENDPOINT") or os.environ.get("SCHEMA_REGISTRY_URL") or ""
    if not sr_key or not sr_secret or not sr_endpoint:
        schema_failures.append(
            "SCHEMA_REGISTRY: live conformance must read the registered subject. "
            "Set SCHEMA_REGISTRY_API_KEY, SCHEMA_REGISTRY_API_SECRET, and SCHEMA_REGISTRY_ENDPOINT "
            "(terraform output schema_registry_api_key / schema_registry_rest_endpoint). "
            "The committed schema file is not the registered subject."
        )
    else:
        for subject, committed, label in (
            (ENRICHED_SUBJECT, enriched_schema, "enriched"),
            (INSIGHTS_SUBJECT, insights_schema, "insights"),
        ):
            live_schema, error = fetch_schema_registry(
                subject,
                endpoint=sr_endpoint,
                api_key=sr_key,
                api_secret=sr_secret,
            )
            if error or live_schema is None:
                schema_failures.append(f"SCHEMA_REGISTRY: {error}")
                continue
            schema_failures.extend(subject_drift(committed, live_schema, label))
            if label == "enriched":
                enriched_schema = live_schema
            else:
                insights_schema = live_schema

    report = evaluate(
        enriched=enriched,
        raw=raw,
        insights=insights,
        enriched_schema=enriched_schema,
        insights_schema=insights_schema,
        expect_vehicles=args.expect_vehicles,
        expect_alerts=args.expect_alerts,
    )
    report.failures.extend(schema_failures)
    report.ok = not report.failures
    _print_report(
        f"backend=lightning env={env_id} cluster={cluster_id}",
        report,
    )
    if iceberg_reason and backend == "auto":
        print(f"NOT_LIVE: {iceberg_reason}")
    proof = {
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "backend": "lightning",
        "environment": env_id,
        "cluster": cluster_id,
        "ok": report.ok,
        "summary": report.summary,
        "failures": report.failures,
        "iceberg": "not_live" if iceberg_reason else "configured",
    }
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    proof_path = out_dir / "proof.json"
    proof_path.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(f"proof={proof_path}")
    return 0 if report.ok else 1


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Query materialized tables and check mesh claims.")
    parser.add_argument("--backend", choices=("auto", "lightning", "iceberg"), default="auto")
    parser.add_argument("--expect-vehicles", type=int, default=None)
    parser.add_argument("--expect-alerts", type=int, default=None)
    parser.add_argument("--require-live", action="store_true")
    parser.add_argument(
        "--out",
        default=str(ROOT / "artifacts" / "verify-confluent" / "materialized-spot"),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    return run_live(args)


if __name__ == "__main__":
    sys.exit(main())
