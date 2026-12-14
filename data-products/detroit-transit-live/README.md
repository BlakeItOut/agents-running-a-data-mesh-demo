# Detroit Transit Live

ODPS v1.1.0 product `00c47dc2-b84e-5d3c-b978-f40639f356fe`. Status `draft`. Maturity **M2**.

The manifest is `detroit-transit-live.odps.yaml`. Contracts are in `contracts/`. Validate with `tools/verify/check_odps_odcs.sh`.

## Ports

| Port | Direction | Endpoint |
| --- | --- | --- |
| `ddot-gtfsrt` | input | `https://www.myddotbus.com/gtfsrt/vehicles`, `/trips`, `/alerts` |
| `gtfs-dimensions` | input | `detroit.transit.dim.gtfs_routes`, `detroit.transit.dim.gtfs_stops`, `detroit.transit.dim.gtfs_route_stop_cell` on `lkc-81owqp7` |
| `portal-dimensions` | input | ArcGIS schools, DDOT bus stops, parcels (current). Not Kafka topics. |
| `raw-vehicle-positions` | output | `detroit.transit.raw.vehicle_positions` (JSON) |
| `enriched-vehicle-positions` | output | `detroit.transit.enriched.vehicle_positions` (Avro, schema id `100001`) |
| `service-alerts` | output | `detroit.transit.service_alerts` (JSON) |

Kafka bootstrap: `lkc-81owqp7.us-east-1.aws.public.confluent.cloud:9092`. Environment `env-n9y8kv`. Flink pool `lfcp-mvx85ox`, statement `detroit-transit-enrich-vehicle-positions`. Schema Registry `lsrc-yoxm98j` at `https://psrc-4m2v5xk.us-east-1.aws.confluent.cloud`.

The enriched contract names subject `detroit.transit.enriched.vehicle_positions-value` as the TopicNameStrategy default. `GET /subjects` returned HTTP 401 on Actions run [49121511725](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49121511725), so that name is not confirmed. The Avro document is not copied into the contract. Raw, alerts, and GTFS dimension values had no Schema Registry frame in that sample, so those contracts do not name a subject.

## Maturity

M2 means the manifest validates and every output port has an ODCS with a schema and an owner. The ladder is [MATURITY.md](../../MATURITY.md).

M3 is not claimed. The supported catalog read is `GET {schema_registry}/catalog/v1/entity/type/kafka_topic/name/{qualifiedName}` with the Schema Registry key in the terraform-state artifact. On `2026-12-14T01:50Z` that read returned HTTP 200 for the raw and enriched topics, and `relationshipAttributes.inputToProcesses` and `outputFromProcesses` were both empty. `/catalog/v1/lineage` on that same host returned HTTP 404. The earlier HTTP 404 in [`flink/agents/lineage.json`](../../flink/agents/lineage.json) is the catalog path on the Kafka and Flink hosts. Detail is [`evidence/lineage-diagnosis.md`](evidence/lineage-diagnosis.md) and [`evidence/lineage-read-2026-12-14.json`](evidence/lineage-read-2026-12-14.json). The signed-in console page remains `https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage`.

Stop columns are filled from `detroit.transit.dim.gtfs_route_stop_cell` when the raw record has no `stop_id`. The live statement `detroit-transit-enrich-vehicle-positions` is phase `COMPLETED` and its SQL contains that join. A read of the enriched topic at `2026-12-14T01:50Z` took the latest 48 records from the `2026-12-14T01:13:10Z` ingest burst: 39 of 39 records with `route_id` had `stop_id`, and 9 of 9 without `route_id` did not. Evidence is [`evidence/stop-resolution-2026-12-14.json`](evidence/stop-resolution-2026-12-14.json). The cell topic is on the cluster and is not in `terraform/topics.tf` or the state topic list. `main.tf` declares Stream Governance `ADVANCED`, which matches the live environment. The enriched contract declares latency of 120 seconds and freshness of 86400 seconds. That declaration is not an M4 claim. Schools are an input only. The Flink SQL does not join them.

PR #87 produced `vehicles=96` and `alerts=2` at `2026-12-13T14:34:23Z`. That shows the topics accept data. It does not make lineage edges visible.
