# Detroit runtime state assertions

`detroit-transit-data-quality` is one continuous Flink statement on the existing Detroit pool. It reads new inserts and update-after records from `detroit.transit.enriched.vehicle_positions` and `detroit.transit.insights`; it skips tombstones and before-images. It reports violations without blocking, changing, or republishing either source. Existing offsets are not backfilled on a fresh deploy. Freshness here is **per record**, not detection of a silent topic.

| Stream | Completeness and validity | Freshness (inclusive) |
| --- | --- | --- |
| Enriched vehicles | Nonblank vehicle ID; latitude and longitude; `event_ts`. If any stop field is present, all four (`stop_id`, `stop_name`, `stop_lat`, `stop_lon`) must be populated. An all-absent stop is allowed by the left join and the nullable [schema contract](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/92). Vehicle and stop coordinates use the Detroit service-area sanity box: latitude `[42.20, 42.52]`, longitude `[-83.35, -82.88]` (not a municipal geofence). If provided, speed is `[0, 35]` m/s and bearing `[0, 360)` degrees. | Kafka record timestamp minus `event_ts`: `−30s` to `+5m`. |
| Route-window insights | Nonblank record key, kind, signal, and agent status; nonblank summary on `SUCCESS`. Route ID, parseable window start/end with start before end, at least one vehicle, and a nonnegative distinct-stop count. Stops can outnumber vehicles across a window. An optional average speed uses the same range as vehicle speed. The insight carries aggregates, not individual vehicle IDs, coordinates, or bearings. | Kafka record timestamp minus `window_end` (UTC): `−30s` to `+10m`. |
| Alert insights (`alert\|…` records) | Same common fields, plus an alert header and parseable `window_start`. This producer puts the feed's ingestion time there (UTC ISO string) or falls back to the GTFS feed timestamp (Unix seconds). Route, vehicle, stop and speed fields are intentionally null for this variant. | Kafka record timestamp minus the alert timestamp carried in `window_start`: `−30s` to `+10m`. This is not the start of the alert's service period. |

### Why Flink, not a Schema Registry ruleset?

The locked Confluent Terraform provider (2.96.0) exposes `confluent_schema.ruleset`, but has no `confluent_data_quality_rule` resource. [Schema Registry CEL rules](https://docs.confluent.io/cloud/current/sr/fundamentals/data-contracts.html#limitations) run in configured client serializers/deserializers; Confluent Flink SQL does not execute them. Registering CEL alongside the schemas would not activate these rules on the producing Flink statements or give them Kafka record timestamp metadata. The provider-supported `confluent_flink_statement` is the runtime equivalent here. It uses [`$rowtime`](https://docs.confluent.io/cloud/current/flink/reference/statements/create-table.html#system-columns), the timestamp on the actual Kafka record, independently of the payload event time. No governance upgrade or schema rewrite is needed.

### The ops backbone

One failed rule produces one [PR #76](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/76) envelope as plain UTF-8 JSON on `detroit.transit.ops.events`. `dataquality.topic.freshness_breached` routes to `feed`; `dataquality.contract.validation_failed` routes to `contract`. Payloads include source topic/key, rule ID, both timestamps, and failure reason, not the original payload. A stable Kafka key/event ID hashes source topic, record key, publication timestamp, and rule ID; repeated observations with that same tuple share an ID. The existing dispatcher's GitHub triggers do not consume Kafka directly; this lane supplies actionable events to backbone consumers and does not change dispatch policy.

### Deploy and verify

Use the isolated [Terraform root](terraform/main.tf) to plan exactly one Flink statement. Do not apply the mesh root to deploy this change; shared cluster and topic configuration is intentionally outside this plan. Keep this root's state in a private location and reuse it for later changes/teardown (if lost, [import the statement](https://registry.terraform.io/providers/confluentinc/confluent/latest/docs/resources/confluent_flink_statement#import) instead of creating a second writer).

Load the existing Flink connection variables using `scripts/ci/load_flink_env_from_tfstate.py` and the private `terraform-state` artifact, as for the other Flink jobs. With those variables exported, from the repository root:

```bash
# WORK is a private persistent directory outside the checkout.
(
  umask 077
  export TF_VAR_flink="$(jq -nc '$ENV | {
    rest_endpoint:.FLINK_REST_ENDPOINT, organization:.FLINK_ORG_ID,
    environment:.FLINK_ENV_ID, compute_pool:.FLINK_COMPUTE_POOL_ID,
    principal:.FLINK_PRINCIPAL_ID, catalog:.FLINK_CATALOG_NAME,
    database:.FLINK_DATABASE_NAME
  }')"
  export TF_VAR_flink_credentials="$(jq -nc '$ENV | {key:.FLINK_API_KEY, secret:.FLINK_API_SECRET}')"
  # The provider also reads these variable names implicitly; use only the explicit inputs above.
  unset FLINK_API_KEY FLINK_API_SECRET FLINK_REST_ENDPOINT FLINK_ORG_ID FLINK_ENV_ID \
    FLINK_PRINCIPAL_ID FLINK_COMPUTE_POOL_ID KAFKA_API_KEY KAFKA_API_SECRET KAFKA_REST_ENDPOINT
  terraform -chdir=flink/data-quality/terraform init -input=false
  terraform -chdir=flink/data-quality/terraform plan -input=false \
    -state="$WORK/data-quality.tfstate" -out="$WORK/data-quality.tfplan"
  # Apply only after reviewing a plan scoped to the assertion statement:
  # terraform -chdir=flink/data-quality/terraform apply -input=false \
  #   -state="$WORK/data-quality.tfstate" "$WORK/data-quality.tfplan"
)

python3 scripts/ci/verify_runtime_data_quality.py read-back
python3 scripts/ci/verify_runtime_data_quality.py explain
# Install jsonschema (the repo verify dependency) for envelope validation:
python3 scripts/ci/verify_runtime_data_quality.py dry-run
```

`read-back` requires `RUNNING`, the intended pool, and the checked-in SQL digest, not only a successful Terraform apply. `dry-run` substitutes synthetic rows for the sources and runs the same predicates and JSON serialization in Confluent, without publishing fixture data. It requires the exact expected violation set, checks the ops envelope and routing, and rejects any event from a healthy fixture. The bounded verification statements delete only themselves.

The existing pool (cap: 5 CFU) and Kafka topic are reused; charge Flink processing to [BUDGET.md](../../BUDGET.md) B1 and Kafka traffic to A2. The statement remains active until the planned demo teardown; include the isolated root in that teardown to stop this compute and retain no statement.
