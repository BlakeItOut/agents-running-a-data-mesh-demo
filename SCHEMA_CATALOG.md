# Schema catalog

Local export of every Detroit mesh topic, its Schema Registry subject, and the semantics agents need. Read this file before calling Schema Registry.

Source of truth for registration is `schemas/registry/topics.json` plus the schema files it names. Terraform (`terraform/schemas.tf`) registers `register: true` subjects at BACKWARD compatibility. Refresh this page with:

```bash
python3 tools/governance/export_schema_catalog.py
```

After a live readback, pass `--live artifacts/schema-registry/subjects.json` so schema ids are filled in.

Broker schema validation (`confluent.value.schema.validation`) is not available on Standard cluster `lkc-81owqp7`. The config key is absent, an incremental alter does not stick, and plain JSON produces succeed. Confluent's cluster matrix lists schema validation as Dedicated-only. Do not set the key. Producers for raw positions, alerts, dimensions, and ops events write plain JSON, so validation would reject them even on a Dedicated cluster.

## Gap at audit (2026-12-13, before this registration)

Cluster `lkc-81owqp7`, environment `env-n9y8kv` (`detroit-transit-mesh`).

| topic | schema at audit | format | compatibility |
| --- | --- | --- | --- |
| `detroit.transit.raw.vehicle_positions` | NONE | plain JSON, no schema id | BACKWARD |
| `detroit.transit.service_alerts` | NONE | plain JSON, no schema id | BACKWARD |
| `detroit.transit.dim.gtfs_routes` | NONE | plain JSON, no schema id | BACKWARD |
| `detroit.transit.dim.gtfs_stops` | NONE | plain JSON, no schema id | BACKWARD |
| `detroit.transit.ops.events` | NONE | plain JSON, no schema id | BACKWARD |
| `detroit.transit.data_products` | NONE | topic empty at audit | BACKWARD |
| `detroit.transit.enriched.vehicle_positions` | id 100001 version 1 | Avro wire format (magic 0x00) | BACKWARD |
| `detroit.transit.insight_input` | id 100003 version 3 | JSON Schema wire format | BACKWARD |
| `detroit.transit.insights` | id 100004 version 1 | JSON Schema wire format | BACKWARD |
| `detroit.civic.raw.open311_requests` | TOPIC ABSENT | not on cluster | BACKWARD |
| `detroit_transit_raw_vehicle_positions_typed` | NONE | listed by metadata; offset fetch returns UNKNOWN_TOPIC_OR_PART | — |
| `detroit_transit_dim_gtfs_routes_typed` | NONE | listed by metadata; offset fetch returns UNKNOWN_TOPIC_OR_PART | — |
| `detroit_transit_dim_gtfs_stops_typed` | NONE | listed by metadata; offset fetch returns UNKNOWN_TOPIC_OR_PART | — |
| `detroit_transit_service_alerts_typed` | NONE | listed by metadata; offset fetch returns UNKNOWN_TOPIC_OR_PART | — |

`detroit.civic.open311.requests` was named in the governance directive and is not on the cluster. The poller name `detroit.civic.raw.open311_requests` is not on the cluster either. The Open311 JSON Schema is in the repo and is not registered.

## Subjects

### `detroit.transit.raw.vehicle_positions`

Raw DDOT vehicle positions from the GTFS-RT poller, before the route and stop join.

- Subject: `detroit.transit.raw.vehicle_positions-value`
- Register: `true`
- Format: `JSON`
- Compatibility: `BACKWARD`
- Schema id: `100009` version `1`
- Schema file: `schemas/registry/raw-vehicle-positions.schema.json`
- Contract: ingest/ddot_gtfsrt normalize_vehicle_position; PR #34 ODCS is the enriched draft
- Product: Detroit Transit Live / domain `transportation` / owner Detroit Mobility Data
- Tags: `Public`, `GTFSRealtime`, `DetroitTransit`
- Produce validation: unsupported

### `detroit.transit.service_alerts`

DDOT GTFS-RT service alerts, including detours, as published by the poller.

- Subject: `detroit.transit.service_alerts-value`
- Register: `true`
- Format: `JSON`
- Compatibility: `BACKWARD`
- Schema id: `100008` version `1`
- Schema file: `schemas/registry/service-alerts.schema.json`
- Contract: ingest/ddot_gtfsrt normalize_alert; no ODCS on main
- Product: Detroit Transit Live / domain `transportation` / owner Detroit Mobility Data
- Tags: `Public`, `GTFSRealtime`, `DetroitTransit`
- Produce validation: unsupported

### `detroit.transit.dim.gtfs_routes`

Compacted DDOT static GTFS routes joined onto live positions.

- Subject: `detroit.transit.dim.gtfs_routes-value`
- Register: `true`
- Format: `JSON`
- Compatibility: `BACKWARD`
- Schema id: `100007` version `1`
- Schema file: `schemas/registry/gtfs-routes.schema.json`
- Contract: tools/dimensions/publish_gtfs_dims.py routes
- Product: Detroit Transit Live / domain `transportation` / owner Detroit Mobility Data
- Tags: `Public`, `Dimension`, `DetroitTransit`
- Produce validation: unsupported

### `detroit.transit.dim.gtfs_stops`

Compacted DDOT static GTFS stops joined onto live positions.

- Subject: `detroit.transit.dim.gtfs_stops-value`
- Register: `true`
- Format: `JSON`
- Compatibility: `BACKWARD`
- Schema id: `100005` version `1`
- Schema file: `schemas/registry/gtfs-stops.schema.json`
- Contract: tools/dimensions/publish_gtfs_dims.py stops
- Product: Detroit Transit Live / domain `transportation` / owner Detroit Mobility Data
- Tags: `Public`, `Dimension`, `DetroitTransit`
- Produce validation: unsupported

### `detroit.transit.ops.events`

Operational events (github, billing, dataquality, agent, infra) that wake gardeners and builders.

- Subject: `detroit.transit.ops.events-value`
- Register: `true`
- Format: `JSON`
- Compatibility: `BACKWARD`
- Schema id: `100006` version `1`
- Schema file: `data-products/build-events/schemas/event-envelope.schema.json`
- Contract: data-products/build-events/build-events.odcs.yaml id 9e4d2b81-3e5f-4c0b-ad6f-2b3c4d5e6f70
- Product: Streamhouse Build Events / domain `platform` / owner Streamhouse Build Platform
- Tags: `Public`, `OpsEvents`, `MeshProduct`
- Produce validation: unsupported

### `detroit.transit.data_products`

Registry of governed data products. Empty at audit; schema is the ODPS identity record.

- Subject: `detroit.transit.data_products-value`
- Register: `true`
- Format: `JSON`
- Compatibility: `BACKWARD`
- Schema id: `100010` version `1`
- Schema file: `schemas/registry/data-products.schema.json`
- Contract: ODPS identity fields; topic had no sampled records
- Product: Detroit mesh product registry / domain `transportation` / owner Detroit Mobility Data
- Tags: `Public`, `MeshProduct`, `DetroitTransit`
- Produce validation: unsupported

### `detroit.transit.enriched.vehicle_positions`

Vehicle positions after the Flink join to GTFS routes and stops. Lightning Table description already set.

- Subject: `detroit.transit.enriched.vehicle_positions-value`
- Register: `true`
- Format: `AVRO`
- Compatibility: `BACKWARD`
- Schema id: `100001` version `1`
- Schema file: `schemas/registry/enriched-vehicle-positions.avsc`
- Contract: PR #34 ODCS 3a9f1c22-8d4e-4b7a-9c01-5e6f7a8b9c0d; live Flink Avro, not the draft field set
- Product: Detroit Transit Vehicle Positions / domain `transportation` / owner Detroit Mobility Data
- Tags: `Public`, `GTFSRealtime`, `DetroitTransit`, `MeshProduct`
- Produce validation: unsupported

### `detroit.transit.insight_input`

Latest enriched position per vehicle, one row, for one-minute route windows.

- Subject: `detroit.transit.insight_input-value`
- Register: `true`
- Format: `JSON`
- Compatibility: `BACKWARD`
- Schema id: `100003` version `3`
- Schema file: `schemas/registry/insight-input.schema.json`
- Contract: flink/agents/04_create_insight_input.sql; adopt the Flink-registered schema
- Product: Detroit Transit Live / domain `transportation` / owner Detroit Mobility Data
- Tags: `DetroitTransit`, `StreamingAgent`
- Produce validation: unsupported

### `detroit.transit.insights`

One Streaming Agent insight per route per closed one-minute window.

- Subject: `detroit.transit.insights-value`
- Register: `true`
- Format: `JSON`
- Compatibility: `BACKWARD`
- Schema id: `100004` version `1`
- Schema file: `schemas/registry/insights.schema.json`
- Contract: flink/agents/06_create_insights.sql; adopt the Flink-registered schema
- Product: Detroit Transit Live / domain `transportation` / owner Detroit Mobility Data
- Tags: `Public`, `DetroitTransit`, `StreamingAgent`, `MeshProduct`
- Produce validation: unsupported

### `detroit.civic.raw.open311_requests`

Open311 requests. Topic is not on the cluster, so no subject is registered.

- Subject: `detroit.civic.raw.open311_requests-value`
- Register: `false`
- Format: `JSON`
- Compatibility: `BACKWARD`
- Schema id: `not in this export` version `—`
- Schema file: `schemas/registry/open311-requests.schema.json`
- Contract: ingest/open311/normalize.py
- Product: Detroit Opportunity Scan / domain `civic` / owner Detroit Mobility Data
- Tags: —
- Produce validation: topic absent

### `detroit_transit_raw_vehicle_positions_typed`

Flink internal topic. Not a mesh port. No subject registered.

- Subject: `(none)`
- Register: `false`
- Format: `—`
- Compatibility: `—`
- Schema id: `not in this export` version `—`
- Schema file: `—`
- Contract: Flink view detroit_transit_raw_vehicle_positions_typed
- Product: — / domain `—` / owner —
- Tags: —
- Produce validation: unsupported

### `detroit_transit_dim_gtfs_routes_typed`

Flink internal topic. Not a mesh port. No subject registered.

- Subject: `(none)`
- Register: `false`
- Format: `—`
- Compatibility: `—`
- Schema id: `not in this export` version `—`
- Schema file: `—`
- Contract: Flink view detroit_transit_dim_gtfs_routes_typed
- Product: — / domain `—` / owner —
- Tags: —
- Produce validation: unsupported

### `detroit_transit_dim_gtfs_stops_typed`

Flink internal topic. Not a mesh port. No subject registered.

- Subject: `(none)`
- Register: `false`
- Format: `—`
- Compatibility: `—`
- Schema id: `not in this export` version `—`
- Schema file: `—`
- Contract: Flink view detroit_transit_dim_gtfs_stops_typed
- Product: — / domain `—` / owner —
- Tags: —
- Produce validation: unsupported

### `detroit_transit_service_alerts_typed`

Flink internal topic. Not a mesh port. No subject registered.

- Subject: `(none)`
- Register: `false`
- Format: `—`
- Compatibility: `—`
- Schema id: `not in this export` version `—`
- Schema file: `—`
- Contract: Flink view name; no alerts view file uses this exact topic
- Product: — / domain `—` / owner —
- Tags: —
- Produce validation: unsupported

## How agents should use this

1. Start here, not at the Schema Registry API. The schema file linked above is the document to parse.
2. Treat BACKWARD as the compatibility mode. Add optional fields in a new version. Do not rename or remove a field a producer already writes.
3. Raw GTFS-RT, alerts, dimensions, and ops events are plain JSON. Enriched positions are Avro with a schema id in the Confluent wire header when Flink wrote them. Insight topics are JSON with that same wire header. Do not decode those values as UTF-8 until the first five bytes are stripped.
4. The PR #34 enriched ODCS (`vehicle-positions-enriched`, contract `3a9f1c22-8d4e-4b7a-9c01-5e6f7a8b9c0d`) is a draft for a placeholder topic and an Avro shape (`event_id`, `event_ts`, `geohash`). The live enriched topic is `detroit.transit.enriched.vehicle_positions` and its bytes are Flink Avro. Use the registered schema, and keep `agency_id` when you project a new version.
5. Flink internal topics whose names start with `detroit_transit_` and end in `_typed` are not mesh ports. Do not register a subject for them.
