# Runbook — Flink enrichment (C4)

## Goal

Raw DDOT vehicle positions enriched with static GTFS **routes** and **stops**,
written to `detroit.transit.enriched.vehicle_positions`.

Live footprint (provided): environment `env-n9y8kv`, cluster `lkc-81owqp7`,
Flink pool `lfcp-mvx85ox` (max 5 CFU, `us-east-1`).

## Preferred path (Actions `flink-statements` workflow)

One workflow restores the private `terraform-state` artifact, loads Kafka + Flink
API keys on the runner only (PR #52 pattern — never logged), applies missing
Terraform (dim topics + Flink IAM), creates statements from `flink/sql/` via the
Confluent Flink Statements API, polls until
`detroit-transit-enrich-vehicle-positions` is **RUNNING**, and publishes GTFS dims.

```bash
# Actions → flink-statements → Run workflow → mode=deploy
gh workflow run flink-statements.yml -f mode=deploy -f publish_dims=true
```

Also auto-runs on push to `main` when Flink SQL / this workflow changes.

### Stream Lineage (screenshot)

- Cluster lineage: https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage
- Enriched topic → **Explore Stream Lineage**: https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/topics/detroit.transit.enriched.vehicle_positions

### Manual CLI read-back

```bash
confluent environment use env-n9y8kv
confluent flink statement list --compute-pool lfcp-mvx85ox
confluent flink statement describe detroit-transit-enrich-vehicle-positions
confluent kafka topic consume detroit.transit.enriched.vehicle_positions \
  --from-beginning --max-messages 5
```

## Service alerts

Already supported by the scaffold: run the DDOT poller with
`--sink kafka --feeds vehicles,alerts` (or include alerts in the default feed
set). Flink is **not** required for `detroit.transit.service_alerts`.

## If live statement deploy is blocked

| Missing | What to do |
| --- | --- |
| Cloud API keys in Actions secrets | Add `CONFLUENT_CLOUD_API_KEY` / `CONFLUENT_CLOUD_API_SECRET` |
| Terraform state artifact | Run `mode=plan` once so state can restore; do not create a second env |
| Flink API principal not yet applied | Apply this PR's `flink_iam.tf` / `flink_statements.tf` |
| Dim topics empty | Run `publish_gtfs_dims.py` after apply |
| Agent workspace has no Confluent credentials | SQL + Terraform ship in git; apply from Actions or a machine with `.env` |

CLI fallback (after IAM exists):

```bash
export FLINK_COMPUTE_POOL_ID=lfcp-mvx85ox
export FLINK_ENV_ID=env-n9y8kv
./scripts/deploy-flink-statements.sh
```

## Cost note

Continuous enrichment burns Flink CFU against [BUDGET.md](../../BUDGET.md)
line **B1**. Stop the statement when idle:
`confluent flink statement stop detroit-transit-enrich-vehicle-positions`.
