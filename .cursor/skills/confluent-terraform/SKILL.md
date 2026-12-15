---
name: confluent-terraform
description: Confluent Terraform provider workflow for this repo — init/plan/apply discipline with plan output as the verification gate. Use when changing terraform/ or reviewing infrastructure diffs.
---

# Confluent Terraform workflow

Declared infrastructure lives under `terraform/`. **`terraform plan` is the verification gate.** Nothing applies without a reviewed plan. Prefer `terraform plan -out=tfplan` so apply uses the exact reviewed artifact.

## Credentials

Variables `confluent_cloud_api_key` and `confluent_cloud_api_secret` are **sensitive and have no defaults**. Supply them via:

```bash
export CONFLUENT_CLOUD_API_KEY=...
export CONFLUENT_CLOUD_API_SECRET=...
# Provider also accepts TF_VAR_*:
export TF_VAR_confluent_cloud_api_key="$CONFLUENT_CLOUD_API_KEY"
export TF_VAR_confluent_cloud_api_secret="$CONFLUENT_CLOUD_API_SECRET"
```

Or a gitignored `terraform.tfvars` / `*.auto.tfvars` (never commit). Use **Cloud API Keys** (org-level), not cluster keys.

## Discipline

```bash
cd terraform
terraform init          # once / when providers change
terraform fmt -check    # or terraform fmt
terraform validate
terraform plan -out=tfplan
# Human (or agent with explicit approval) reviews the plan
terraform apply tfplan  # only after plan review
```

Rules for agents in this repo:

1. Run **init → validate → plan** freely for inspection.
2. **Never** run `terraform apply` (or `-auto-approve`) unless the user explicitly asked to apply a reviewed plan.
3. Treat plan diffs as the source of truth for “what would change.”
4. Do not edit state by hand; do not commit `*.tfstate` or `.terraform/`.

## What this scaffold declares

| Resource | Display / name theme |
| --- | --- |
| Environment | `detroit-transit-mesh` (Stream Governance package `ADVANCED`) |
| Schema Registry cluster | data source `confluent_schema_registry_cluster.detroit_transit` (`lsrc-yoxm98j`, `us-east-1`); provider ~> 2.0 has no cluster resource — package is set on the environment |
| Kafka cluster | `detroit-transit-cluster` |
| Flink compute pool | `detroit-transit-flink-pool` |
| Topics | `detroit.transit.raw.vehicle_positions`, `detroit.transit.enriched.vehicle_positions`, `detroit.transit.service_alerts`, `detroit.transit.data_products` |
| Tableflow Iceberg | `detroit.transit.enriched.vehicle_positions` and `detroit.transit.insights` only, customer S3 in AWS us-east-1. Own root `terraform/tableflow-iceberg/` so the main reconcile plan does not need AWS credentials |

Supporting pieces: cluster admin service account, API key, and `CloudClusterAdmin` binding so topics can be managed via the Kafka REST API.

## After apply

```bash
terraform output
terraform output -json   # sensitive keys for local .env / MCP — do not log secrets into chat
```

Wire outputs into `.env` for Confluent CLI and `.cursor/mcp-confluent.yaml` interpolation (see README). Cross-check actual cloud state with the `confluent-cli` skill and MCP reads; see `VERIFICATION.md`.
