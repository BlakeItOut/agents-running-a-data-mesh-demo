# Materialized table spot checks

Prove a mesh claim by querying the materialized table. Lightning Tables answer for current state. Iceberg tables are the record once Tableflow is live. Flink statement status, workflow logs, and broker offsets are not this proof.

## Sub-features

- `enriched-vs-raw` compares enriched row count and newest event time to the raw topic.
- `insights-presence` reads vehicle-window rows and `service_summary` alert rows. The 96-vehicle / 2-alert claim is `--expect-vehicles 96 --expect-alerts 2`.
- `schema-conformance` checks materialized rows against the Schema Registry subject for that topic.
- `iceberg-record` runs the same checks against the Iceberg snapshot once the bucket and `table_path` exist.

## How to get to it (user POV)

- From the repo: `tools/verify/check_materialized_spot.sh`.
- Fixture proof, no credentials: `python3 tools/verify/test_materialized_spot.py`. The 96/2 rows live in `tools/verify/fixtures/materialized_spot/claim_96_2.py`.
- Live Lightning query: environment `env-n9y8kv`, cluster `lkc-81owqp7`, endpoint `https://sql.us-east-1.aws.confluent.cloud/query/v1`.

## Driving it with the spot-check script

Preconditions:

- Fixture run: Python 3 only. No network.
- Live Lightning run: `CONFLUENT_CLOUD_API_KEY` and `CONFLUENT_CLOUD_API_SECRET`.
- Live schema check: `SCHEMA_REGISTRY_API_KEY`, `SCHEMA_REGISTRY_API_SECRET`, and `SCHEMA_REGISTRY_ENDPOINT` (terraform output `schema_registry_rest_endpoint`).
- Raw topic baseline, because raw is not a Lightning Table and not an Iceberg topic: `BOOTSTRAP_SERVERS`, `KAFKA_API_KEY`, `KAFKA_API_SECRET`, and the `confluent-kafka` package. The check reads the topic. It does not use log end offsets.
- Iceberg record: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `TABLEFLOW_ICEBERG_BUCKET` or `TABLEFLOW_TABLE_PATHS` (terraform output `tableflow_iceberg_table_paths`) plus the `aws` CLI. Until those exist the live result says `NOT_LIVE` and Lightning remains the current-state surface.

- **Fixtures.** Run `python3 tools/verify/test_materialized_spot.py`. Exit `0`. Eleven cases, including the 96-vehicle / 2-alert claim, a count gap, a stale enriched table, a missing alert class, an unknown column, a missing `vehicle_id`, string-encoded numbers, a truncated cap, and an Iceberg snapshot field set.
- **Live.** Run `tools/verify/check_materialized_spot.sh`. With Cloud API keys it POSTs `SELECT *` (no `COUNT`) and writes `artifacts/verify-confluent/materialized-spot/proof.json`. Exit `0` only when count parity, freshness (900s), insights presence, and schema conformance pass. Exit `0` with a `SKIP:` line when the Cloud API key is unset. `MATERIALIZED_SPOT_REQUIRE_LIVE=1` turns that skip into a failure.
- **Pinned claim.** Run `python3 tools/verify/check_materialized_spot.py --expect-vehicles 96 --expect-alerts 2` against the live tables. Those numbers are the PR #87 batch, not a permanent fleet size. The fixture locks the arithmetic. The live run reports whatever the table returns.
- **Proof.** `proof.json` fields `ok`, `summary.enriched_rows`, `summary.raw_rows`, `summary.insights_alerts`, and `failures`. A green `verify-gate` without those fields is not this proof.

## Gotchas

- Lightning SQL rejects `COUNT`, `MAX`, `JOIN`, and `GROUP BY`. Hitting 5000 rows fails the count. A shorter result is not rounded up.
- A Lightning Table can be `ACTIVE` and still reject SQL. Console capture 2026-12-14 6:23 PM PT: SQL preview on `detroit.transit.enriched.vehicle_positions` returns `Bad Request: This topic has an unsupported changelog mode of retract. Only append, upsert changelog mode(s) are currently supported.` The Messages view still shows rows (1,103 in the last hour). That view is not the spot check. The enrich statement must materialize with `changelog.mode=upsert` (`flink/sql/03_enrich_vehicle_positions.sql`). The check reports `CHANGELOG_MODE` and fails.
- `detroit.transit.insights` has no Lightning Table today. The insights query fails until one exists or Iceberg is live. That failure is the check. Do not substitute the Streaming Agent's own `agent_status`.
- The raw topic is the baseline, not a second materialized product. Do not cite watermarks as the raw row count.
- Schema conformance reads the registered subject. The file under `schemas/registry/` is the fixture stand-in and the drift comparison, not a pass of the live check by itself.
- Iceberg `total-records` can prove a count and a field list. It cannot prove freshness or the alert class without row values.
- Do not delete the Tableflow topic or the bucket as verification cleanup.
