# Verification: declared vs actual Confluent state

This project treats Confluent Cloud as **declarative infrastructure**. Three complementary views make the setup checkable before any change lands.

## 1. Declared state — Terraform

Source of truth: `terraform/*.tf`.

| Declared resource | Expected identity |
| --- | --- |
| Environment | `detroit-transit-mesh` |
| Kafka cluster | `detroit-transit-cluster` |
| Flink compute pool | `detroit-transit-flink-pool` |
| Topics | `detroit.transit.raw.vehicle_positions`, `detroit.transit.enriched.vehicle_positions`, `detroit.transit.service_alerts`, `detroit.transit.data_products` |

**Gate:** always run a plan and review it before apply.

```bash
cd terraform
terraform init
terraform validate
terraform plan -out=tfplan
# Review: creates / changes / destroys
# Only then: terraform apply tfplan
```

- Empty plan after a successful apply ⇒ declared state matches Terraform's last known remote state.
- Non-empty plan ⇒ **diff before any change**; do not apply until the diff is intentional.
- Agents must not `terraform apply` without an explicit human request (see `.cursor/skills/confluent-terraform`).

## 2. Actual state — Confluent CLI (reads)

CLI reads confirm what exists in the cloud account, independent of local state files:

```bash
confluent environment list
confluent kafka cluster list
confluent kafka topic list
confluent flink compute-pool list
```

Compare display names and topic names to the table above. Mismatches mean either drift (manual Console/CLI edits), wrong environment context, or Terraform not yet applied.

Prefer describe/list/consume-with-limits over create/update/delete. Mutating via CLI bypasses the plan gate and breaks the declarative picture.

## 3. Agent-facing actual state — Confluent MCP

`.cursor/mcp.json` launches [`@confluentinc/mcp-confluent`](https://github.com/confluentinc/mcp-confluent) with `.cursor/mcp-confluent.yaml`. Credentials and endpoints are `${ENV_VAR}` placeholders filled from the developer environment (see README).

Use MCP tools for **inspection** (topics, cluster metadata, Flink statements, environments) while working in Cursor / Grok Build. Prefer read-only usage for verification; treat mutating MCP tools like unreviewed CLI changes.

Together:

```
Terraform plan  →  what *would* change in declared state
CLI / MCP reads →  what *is* in the account right now
Diff those      →  approve, then apply the reviewed plan only
```

## Suggested verification loop

1. `terraform plan` — expect no unexpected destroys; note creates if greenfield.
2. After apply: `terraform output quick_start_info` — capture ids/endpoints into local `.env` (gitignored).
3. CLI: `topic list` and `flink compute-pool list` match outputs.
4. MCP: list topics / describe cluster from the IDE agent session.
5. Before the next infra PR: plan again; attach or paste the non-sensitive plan summary in the PR.

## What this does *not* replace

- Schema Registry subject evolution and Streaming Agent DDL still need their own reviews once added.
- Cost controls (`terraform destroy`, pausing Flink statements) remain a human responsibility.
- Secrets must never appear in plan pasted to tickets without redaction; use `terraform output` locally, not in chat logs.

## pstack: prove-it-works on this stack

This repo vendors [pstack](https://github.com/cursor/plugins/tree/main/pstack) (Lauren Tan / poteto, MIT) under `.cursor/skills/`, including **`principle-prove-it-works`** and **`principle-sequence-verifiable-units`**. Mapped onto Confluent:

| pstack idea | This repo |
| --- | --- |
| Prove against the **real artifact**, not a proxy | Live Confluent Cloud (and Terraform's view of it) — not "HCL looks right" or "CI was green" |
| **Terraform plan** | **Declared state** — what we intend; the diff gate before apply |
| **Confluent CLI / MCP reads** | **Actual state** — what exists in the account right now |
| **`verify-confluent` skill** | **The gate every change passes through** — feature map under `.cursor/skills/verify-confluent/features/` |

**Rule:** an agent may not claim Confluent work is done unless it cites evidence from `verify-confluent` (validate/plan output, CLI read-back, or MCP query). A successful `terraform apply` or a green build is a proxy and does **not** satisfy prove-it-works here.

Sequence work as verifiable units (plan → apply only when approved → CLI/MCP confirm topics/pool → next unit). See `.cursor/skills/verify-confluent/SKILL.md` and `.cursor/skills/pstack-NOTICE.md`.

For the `mesh.telemetry` data product, use `.cursor/skills/verify-mesh-telemetry/` the same way: ODPS/ODCS validation and a live JSONL emit are proof; editing the manifest is not. Swarm/arena modes stay forbidden until the relevant `verify-*` skill exists and is green — see `STEERING.md`.
