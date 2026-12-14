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
| `sql/01e0_drop_route_stop_cell_view.sql` | Drop the cell view before recreating it |
| `sql/01e_dim_gtfs_route_stop_cell_view.sql` | Typed view over the route-stop cell topic |
| `sql/03_enrich_vehicle_positions.sql` | **Primary** continuous enrichment |
| `sql/04_service_alerts.sql` | Docs: alerts path is the DDOT poller, not Flink |

## Deploy path (Actions)

Preferred: `.github/workflows/flink-statements.yml` (`workflow_dispatch` or push
to `main` on Flink paths). Same credential pattern as PR #52 ingest-pollers:

1. Restore private `terraform-state` artifact on the runner.
2. Terraform apply for dim topics + Flink IAM (Cloud API keys = provider auth only).
3. Load `flink_api_key` / `cluster_admin_api_key` from state (masked; scrubbed).
4. Create statements from `flink/sql/` via Flink Statements REST API; poll until
   `detroit-transit-enrich-vehicle-positions` is **RUNNING**.
5. Publish GTFS dims to compacted topics.

```bash
gh workflow run flink-statements.yml -f mode=deploy
```

Stream Lineage screenshot:
https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage

Manual CLI fallback: `scripts/deploy-flink-statements.sh`. See
[docs/runbooks/flink-enrichment.md](../docs/runbooks/flink-enrichment.md).

## Service alerts

The scaffold already routes GTFS-RT `/gtfsrt/alerts` →
`detroit.transit.service_alerts` through `ingest/ddot_gtfsrt` (no Flink
writer). Keep that path; do not dual-write with Flink.
