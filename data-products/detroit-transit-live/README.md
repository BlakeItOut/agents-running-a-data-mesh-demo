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

M2 means the manifest validates and every output port has an ODCS with a schema and an owner. [MATURITY.md](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/40) is on PR #40, not on `main`.

M3 is not claimed until a Schema Registry key reads Stream Catalog lineage. The HTTP 404 in [`flink/agents/lineage.json`](../../flink/agents/lineage.json) is the catalog path on the Kafka and Flink hosts. The diagnosis is [`evidence/lineage-diagnosis.md`](evidence/lineage-diagnosis.md).

Stop columns are filled from `detroit.transit.dim.gtfs_route_stop_cell` when the raw record has no `stop_id`. That topic was created with the Kafka admin API (168,782 compacted records). It is not in `terraform/topics.tf`. An apply of this root would set stream governance back to ESSENTIALS, and the live environment is ADVANCED. A replay at `2026-12-13T15:43:49Z` returned non-null `stop_id` on 12 of 12 enriched records. Evidence is [`evidence/stop-resolution-2026-12-13.json`](evidence/stop-resolution-2026-12-13.json). The enriched contract declares freshness of 86400 seconds and enrichment latency of 120 seconds. Schools are still an input only. The Flink SQL does not join them.
