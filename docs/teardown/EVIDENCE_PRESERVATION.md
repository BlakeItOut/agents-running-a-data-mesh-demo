# Pre-destroy evidence preservation

Destroying `env-n9y8kv` deletes the cluster, the Flink pool, Schema Registry `lsrc-yoxm98j`, topics, schemas, and the service accounts inside that environment. Git history survives. Anything that exists only in Confluent does not.

Do this export before anyone runs `terraform-teardown` with `confirm=DESTROY`, `atlas=ATLAS`, and `submission_filed=FILED`. This checklist does not call Confluent. Status is from the repo and from state artifact `16697698816` (2026-12-13T21:37:53Z, serial 150).

## Required before destroy

| # | Export | Why teardown loses it | Status at staging |
| --- | --- | --- | --- |
| 1 | **Stream Lineage screenshot** | The console graph at `https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage` dies with the cluster. The form needs a public image, not the login URL. | **Missing.** No `.png` in the repo. [submission/lineage-export.json](../submission/lineage-export.json) and [flink/agents/lineage.json](../flink/agents/lineage.json) are declared graphs, not the console screenshot. [submission/LINEAGE.md](../submission/LINEAGE.md) records the capture target. |
| 2 | **Flink SQL** | Statements are **not** in state serial 150 (`enable_flink_tf_statements` defaults to false). The destroy plan does not archive `spec.statement`. The gated run deletes whatever the Flink API still lists. | **Git copies exist** under [flink/sql/](../flink/sql/) and [flink/agents/](../flink/agents/). The enrich statement matched [flink/sql/03_enrich_vehicle_positions.sql](../flink/sql/03_enrich_vehicle_positions.sql) at 2026-12-13T15:07:17Z (SHA-256 `12519e22744667ef20a62a3aa406e4404c6419b7f56b80ed8b44346f56b8547a`, [SUBMISSION.md](../SUBMISSION.md)). **Re-read every live statement before destroy** and save any `spec.statement` that is not byte-identical to git. |
| 3 | **Schemas** | Schema Registry `lsrc-yoxm98j` is removed with the environment. | **Git matches the state snapshot when JSON is normalized** for the governed subjects except one. Registered `detroit.transit.ops.events-value` is an older subset of [data-products/build-events/schemas/event-envelope.schema.json](../data-products/build-events/schemas/event-envelope.schema.json) (later payload fields are only in git). The enriched subject is Avro id `100001`; [schemas/registry/enriched-vehicle-positions.avsc](../schemas/registry/enriched-vehicle-positions.avsc) matches the state copy when normalized. SUBMISSION.md did not keep the raw schema string. **Export subjects again at teardown time.** The state snapshot is not that moment. |
| 4 | **SUBMISSION.md** | The form is not stored in Confluent. Destroy does not delete the file. Filing is the gate, not the file. | **In git.** The form is **not filed**. The business-problem paragraph is empty on purpose. Stream Lineage screenshot, app screenshot, job title, company, and work email are UNVERIFIED in [SUBMISSION.md](../SUBMISSION.md). The workflow refuses destroy until `submission_filed=FILED`. |
| 5 | **Cycle logs** | [CYCLELOG.md](../CYCLELOG.md) is in git. The Kafka topic `detroit.transit.ops.events` is destroyed with `lkc-81owqp7`. Actions artifacts named `ops-events-*` expire (14-day retention). | **Narrative log is in git.** Download any `ops-events-*` artifact still needed. A topic consume is a live read and is not part of this staged plan. |

## Last Flink statement list to re-export

Read at 2026-12-13T15:07:17Z ([SUBMISSION.md](../SUBMISSION.md)). Not a current API read.

| Statement | Phase then |
| --- | --- |
| `detroit-transit-live-insights` | RUNNING |
| `detroit-transit-live-alert-insights` | RUNNING |
| `detroit-transit-insight-input-copy` | RUNNING |
| `detroit-transit-create-live-agent` | COMPLETED |
| `detroit-transit-create-llm-model` | COMPLETED |
| `detroit-transit-dim-gtfs-routes` | COMPLETED |
| `detroit-transit-dim-gtfs-routes-view` | COMPLETED |
| `detroit-transit-dim-gtfs-stops` | COMPLETED |
| `detroit-transit-dim-gtfs-stops-view` | COMPLETED |
| `detroit-transit-drop-insight-input` | COMPLETED |
| `detroit-transit-drop-live-agent` | COMPLETED |
| `detroit-transit-enrich-vehicle-positions` | COMPLETED |
| `detroit-transit-enriched-vehicle-positions` | COMPLETED |
| `detroit-transit-insight-input-table` | COMPLETED |
| `detroit-transit-insights-table` | COMPLETED |
| `detroit-transit-raw-vehicle-positions` | COMPLETED |
| `detroit-transit-raw-vehicle-positions-view` | COMPLETED |
| `detroit-transit-service-alerts-table` | COMPLETED |
| `detroit-transit-service-alerts-typed-view` | COMPLETED |
| `detroit-transit-tumble-probe` | FAILED |

The three RUNNING statements are the CFU burn (B1/B2). Stop commands for those three are in [flink/agents/README.md](../flink/agents/README.md). The gated workflow deletes every statement the API lists, not only these twenty.

## Also keep for a rebuild

These are already in git and are the rebuild source. Confirm they are on `main` before destroy:

- `terraform/` (environment, Standard cluster, pool `max_cfu = 5`, topics, governance)
- `schemas/registry/` and `schemas/registry/topics.json`
- `flink/sql/` and `flink/agents/`
- ODPS/ODCS under `data-products/`
- [docs/evidence/lightning-enriched.proof.json](../evidence/lightning-enriched.proof.json)
- [SUBMISSION.md](../SUBMISSION.md) and [submission/lineage-export.json](../submission/lineage-export.json)

Topics in the 2026-12-13 live list that have **no** `confluent_kafka_topic` in state serial 150, and that disappear with the cluster rather than as their own destroy action:

- `detroit.transit.insight_input`
- `detroit.transit.insights`
- `detroit_transit_dim_gtfs_routes_typed`
- `detroit_transit_dim_gtfs_stops_typed`
- `detroit_transit_raw_vehicle_positions_typed`
- `detroit_transit_service_alerts_typed`

`detroit.civic.open311.requests` is in `terraform/topics.tf` and was **not** in that live list or in this state.

## Do not commit

- `terraform.tfstate` or `terraform.tfstate.backup` (API secrets). Keep the private `terraform-state` artifact until destroy finishes. Newest artifact `16697698816` was created 2026-12-13T21:37:53Z with 14-day retention.
- The binary `tfplan-destroy`. The workflow uploads redacted plan text only.
- Cloud API keys, the cluster admin secret, the Flink secret, or the Schema Registry secret.

After destroy, confirm the orphan key id `E2KJSQQ3OUCJJVYN` from [SECURITY_AUDIT.md](../SECURITY_AUDIT.md) is revoked. It is in no retained state artifact, so this plan does not delete it.

## Checklist

- [ ] Public Stream Lineage screenshot saved outside the cluster
- [ ] Live Flink `spec.statement` values compared to `flink/sql` and `flink/agents`, drift saved
- [ ] Schema Registry subjects exported at teardown time
- [ ] SUBMISSION.md form filed (`submission_filed=FILED` is an attestation of that filing)
- [ ] CYCLELOG.md is on `main`, and any `ops-events-*` artifacts still needed are downloaded
- [ ] `terraform-state` artifact is unexpired
- [ ] If Tableflow Iceberg has been applied, destroy `terraform/tableflow-iceberg` from artifact `terraform-state-tableflow` with Confluent and AWS credentials, after that root's plan is logged. Artifact `16697698816` does not include it. See [tableflow-iceberg-inventory.md](tableflow-iceberg-inventory.md).
- [ ] Only then: Atlas runs the gated destroy
