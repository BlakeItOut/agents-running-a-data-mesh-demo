---
name: confluent-cli
description: Confluent CLI workflows for this Detroit-transit streaming repo — login, environment/cluster selection, Kafka topic management, and Flink statements. Use when an agent needs to inspect or operate Confluent Cloud via the CLI.
---

# Confluent CLI workflows

Prefer **read** commands for verification. Mutating CLI commands are for local debugging only; durable infrastructure changes go through Terraform (see `confluent-terraform` skill). Plan output is the change gate — do not apply Terraform or create cloud resources from ad-hoc CLI without an explicit human request.

## Prerequisites

- [Confluent CLI](https://docs.confluent.io/confluent-cli/current/install.html) installed (`confluent version`)
- Cloud API key/secret in the environment (see repo `.env.example`)
- After apply: cluster id, bootstrap, Flink pool id from `terraform output`

## Login and context

```bash
# Interactive login (local developer machine)
confluent login --save

# Or non-interactive with Cloud API keys already exported
export CONFLUENT_CLOUD_API_KEY=...
export CONFLUENT_CLOUD_API_SECRET=...

# List and select environment / Kafka cluster
confluent environment list
confluent environment use <env-id>

confluent kafka cluster list
confluent kafka cluster use <lkc-id>
```

Store the active context so later commands target Detroit transit:

```bash
confluent environment describe
confluent kafka cluster describe
```

Expected display names from this repo's Terraform scaffold: environment `detroit-transit-mesh`, cluster `detroit-transit-cluster`.

## Kafka topic management (read-first)

```bash
# Inventory (compare to terraform/topics.tf)
confluent kafka topic list

# Inspect a Detroit transit topic
confluent kafka topic describe detroit.transit.raw.vehicle_positions
confluent kafka topic describe detroit.transit.enriched.vehicle_positions
confluent kafka topic describe detroit.transit.service_alerts
confluent kafka topic describe detroit.transit.data_products

# Peek at data (consume carefully; prefer limited messages)
confluent kafka topic consume detroit.transit.raw.vehicle_positions --from-beginning --max-messages 5
```

Create/update/delete topics via **Terraform**, not one-off `confluent kafka topic create`, unless a human explicitly asks for a temporary CLI change.

## Flink statements

```bash
# Compute pools in the active environment
confluent flink compute-pool list
confluent flink compute-pool describe <lfcp-id>

# Interactive Flink SQL shell (uses compute pool + catalog/database)
confluent flink shell --compute-pool <lfcp-id>

# Non-interactive statement (example: read-only show)
confluent flink statement create \
  --compute-pool <lfcp-id> \
  --sql "SHOW TABLES;"
```

For project Flink SQL naming and enrichment patterns, use the `flink-sql` skill. For Streaming Agents (`CREATE AGENT`, tools, models), use the `confluent-streaming-agents` skill.

## Verification checklist (CLI)

1. Environment and cluster display names match Terraform variables.
2. Topic list includes the four Detroit transit topics (and no unexpected extras you own).
3. Flink compute pool exists and is `PROVISIONED`.
4. Diff any mismatch against `terraform plan` before changing declared state.

See also: `VERIFICATION.md` at the repo root.
