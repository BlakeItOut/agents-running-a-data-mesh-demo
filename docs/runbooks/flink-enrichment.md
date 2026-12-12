# Runbook — Flink enrichment (C4)

## Goal

Raw DDOT vehicle positions enriched with static GTFS **routes** and **stops**,
written to `detroit.transit.enriched.vehicle_positions`.

Live footprint (provided): environment `env-n9y8kv`, cluster `lkc-81owqp7`,
Flink pool `lfcp-mvx85ox` (max 5 CFU, `us-east-1`).

## Preferred path (Terraform + Actions)

1. Merge the Flink enrichment PR (dim topics + Flink IAM + statements).
2. Actions → **terraform** → `mode=plan` → review plan evidence (BUDGET B1).
3. Actions → **terraform** → `mode=apply` (restores `terraform-state` artifact).
4. Publish dimensions (needs Kafka API key/secret from apply outputs / secrets):
   ```bash
   set -a && source .env && set +a
   python3 tools/dimensions/load_gtfs_static.py
   python3 tools/dimensions/publish_gtfs_dims.py
   ```
5. Confirm continuous statement:
   ```bash
   confluent environment use env-n9y8kv
   confluent flink statement list --compute-pool lfcp-mvx85ox
   confluent flink statement describe detroit-transit-enrich-vehicle-positions
   ```
6. Sample enriched topic (cluster API key):
   ```bash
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
