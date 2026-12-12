# Flink SQL — Detroit Transit Live enrichment

Versioned Flink SQL for Confluent Cloud (`detroit-transit-mesh` /
`detroit-transit-cluster` / compute pool `detroit-transit-flink-pool`).

## Layout

| File | Role |
| --- | --- |
| `sql/01_create_dim_tables.sql` | Bundle: GTFS routes + stops dim DDL |
| `sql/01a_*.sql` / `01b_*.sql` | One-statement dim DDL (Terraform) |
| `sql/02_create_stream_tables.sql` | Bundle: raw / enriched / alerts DDL |
| `sql/02a_*.sql` … `02c_*.sql` | One-statement stream DDL (Terraform) |
| `sql/03_enrich_vehicle_positions.sql` | **Primary** continuous enrichment `INSERT` |
| `sql/04_service_alerts.sql` | Docs: alerts path is the DDOT poller, not Flink |

## Deploy path (extends Terraform / Actions scaffold)

1. **Declare** dim topics + Flink IAM + statements in `terraform/` (`topics.tf`,
   `flink_iam.tf`, `flink_statements.tf`).
2. **Plan / apply** via `.github/workflows/terraform.yml` (same local-state
   artifact pattern as PR #33 / #48). Set `enable_flink_statements=true`
   (default).
3. **Publish** static GTFS dims:
   ```bash
   python3 tools/dimensions/load_gtfs_static.py
   python3 tools/dimensions/publish_gtfs_dims.py
   ```
4. **Verify** (live): `confluent flink statement list` shows
   `detroit-transit-enrich-vehicle-positions`; peek
   `detroit.transit.enriched.vehicle_positions`.

Manual / recovery CLI path: `scripts/deploy-flink-statements.sh`
(requires Confluent CLI + Flink context). See
[docs/runbooks/flink-enrichment.md](../docs/runbooks/flink-enrichment.md).

## Service alerts

The scaffold already routes GTFS-RT `/gtfsrt/alerts` →
`detroit.transit.service_alerts` through `ingest/ddot_gtfsrt` (no Flink
writer). Keep that path; do not dual-write with Flink.
