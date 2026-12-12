---
name: flink-sql
description: Flink SQL conventions for the Detroit-transit project — catalogs, topic-backed tables, enrichment patterns, and statement hygiene. Use when writing or reviewing Flink SQL for this repo.
---

# Flink SQL conventions (Detroit transit)

## Catalog and database

In Confluent Cloud for Apache Flink, the **catalog** is the environment display name and the **database** is the Kafka cluster display name (defaults in MCP config):

- Catalog: `detroit-transit-mesh`
- Database: `detroit-transit-cluster`

```sql
USE CATALOG `detroit-transit-mesh`;
USE `detroit-transit-cluster`;
SHOW TABLES;
```

Statements should run against the Terraform-managed compute pool `detroit-transit-flink-pool` (id from `terraform output` / CLI).

## Topic → table mapping

| Kafka topic | Role |
| --- | --- |
| `detroit.transit.raw.vehicle_positions` | Ingest / raw GTFS-RT style vehicle positions |
| `detroit.transit.enriched.vehicle_positions` | Cleaned, joined, or agent-enriched positions |
| `detroit.transit.service_alerts` | Service alerts / disruptions |
| `detroit.transit.data_products` | Curated data-product output stream |

Prefer matching Flink table names to topic names (quoted identifiers when using dots):

```sql
CREATE TABLE IF NOT EXISTS `detroit.transit.raw.vehicle_positions` (
  vehicle_id STRING,
  trip_id STRING,
  route_id STRING,
  latitude DOUBLE,
  longitude DOUBLE,
  bearing DOUBLE,
  speed DOUBLE,
  event_ts TIMESTAMP_LTZ(3),
  WATERMARK FOR event_ts AS event_ts - INTERVAL '30' SECOND
) WITH (
  'connector' = 'confluent',
  'topic' = 'detroit.transit.raw.vehicle_positions'
  -- value.format / key.format set per Schema Registry conventions
);
```

Exact `WITH` options depend on Schema Registry subjects once schemas are registered. Do not invent production schemas without checking SR / Terraform schema resources.

## Enrichment pattern

1. **Read** raw vehicle positions (and optionally service alerts).
2. **Enrich** with static GTFS routes/stops (`detroit.transit.dim.gtfs_*`) via processing-time temporal joins — see `flink/sql/03_enrich_vehicle_positions.sql`.
3. **Write** to `detroit.transit.enriched.vehicle_positions`.
4. Publish governed products to `detroit.transit.data_products` (stable contracts only).

Service alerts: prefer the DDOT poller → `detroit.transit.service_alerts` path (scaffold); do not dual-write with Flink.

Keep enrichment **idempotent** and watermark-aware. Prefer explicit column lists over `SELECT *` in sinks. Durable SQL lives under `flink/sql/`; Terraform deploys statements when `enable_flink_statements=true`.

## Statement hygiene

- Name statements with a `detroit-transit-` prefix (e.g. `detroit-transit-enrich-positions`).
- Prefer `CREATE TABLE IF NOT EXISTS` / `CREATE VIEW IF NOT EXISTS` for repeatable applies.
- Put durable SQL under version control (e.g. future `flink/` or agent-generated paths); do not leave production logic only in the Cloud Console.
- Destroy or stop unused continuous statements to control Flink CFU cost.

## Streaming Agents

Agent DDL (`CREATE MODEL`, `CREATE TOOL`, `CREATE AGENT`, `AI_RUN_AGENT`) follows the `confluent-streaming-agents` skill. Keep agent I/O tables aligned with the topic map above.
