---
name: verify-confluent
description: Prove Confluent Cloud changes in this Detroit-transit repo against live state — terraform validate/plan, Confluent CLI read-backs, and MCP queries. Use before claiming infrastructure or streaming setup work is done; a successful apply or green build alone is not proof.
---

# Verify Confluent (Detroit transit)

An agent's claim of **done** must be backed by at least one **live check** from this skill: Terraform plan/validate output, Confluent CLI read-backs, or Confluent MCP queries. **A successful `terraform apply` or a green CI build alone does not count.**

This is the project-local verification skill produced for this repo (pstack `create-verification-skill` pattern). Feature recipes live in `features/`.

## Launch

There is no long-lived app server. "Launch" means a usable verification context:

1. Repo root; Confluent skills and Terraform under `terraform/`.
2. Credentials loaded from a gitignored `.env` (see `.env.example`) — **Cloud API keys**, not placeholders:
   ```bash
   set -a && source .env && set +a
   export TF_VAR_confluent_cloud_api_key="$CONFLUENT_CLOUD_API_KEY"
   export TF_VAR_confluent_cloud_api_secret="$CONFLUENT_CLOUD_API_SECRET"
   ```
3. Tools on `PATH`: `terraform` (>= 1.0), `confluent` CLI (for CLI features), `npx` (for MCP).
4. Optional: Cursor MCP server `confluent` from `.cursor/mcp.json` with env vars interpolated via `.cursor/mcp-confluent.yaml`.

Ready means: `terraform -chdir=terraform validate` exits 0 **and** (when claiming cloud state) CLI or MCP can list the Detroit transit environment. A process that merely exists is not ready.

Teardown of cloud resources is **out of scope** for routine verification — never `terraform destroy` as cleanup for a proof run.

## Doctor

Run first whenever anything looks off (read-only):

```bash
test -n "$CONFLUENT_CLOUD_API_KEY" && test -n "$CONFLUENT_CLOUD_API_SECRET"
terraform -chdir=terraform validate
test -f .cursor/mcp.json && test -f .cursor/mcp-confluent.yaml
command -v confluent >/dev/null && confluent environment list
```

Doctor fails if keys are empty placeholders, validate fails, or (when CLI is required for the feature) auth/context cannot list environments. Do not drive a shared production account you did not intend to inspect.

## Drive

Prefer the feature map under `features/`. Harnesses, in order of preference:

1. **Terraform** — `validate`, `plan -no-color` (declared state / diffs). Never treat `apply` success as the proof.
2. **Confluent CLI** — `environment`, `kafka cluster`, `kafka topic`, `flink compute-pool`, `flink statement` **list/describe** only unless the human asked to mutate.
3. **MCP** — Confluent MCP read tools (topics, cluster, Flink, environments) configured in `.cursor/mcp.json`.

Pair every user-visible claim with an exact command (or MCP tool invocation) and an observable result. Save transcripts under `artifacts/verify-confluent/<feature>/` (gitignored locally if huge; keep small excerpts in the PR when needed).

## Evidence

Proof standards:

| Claim | Acceptable evidence | Not evidence |
| --- | --- | --- |
| Config is valid | `terraform validate` exit 0 + stdout | Edited a `.tf` file |
| Declared state matches intent | `terraform plan` with reviewed diff / empty plan | `apply` completed |
| Cloud resource exists | CLI `list`/`describe` or MCP read showing name/id | Terraform state file alone |
| Topic topology | CLI/MCP topic list includes all four Detroit topics | Topic names only in `.tf` |
| Flink pool ready | CLI/MCP compute pool `PROVISIONED` (or equivalent) | Pool resource in HCL |
| Flink SQL/agent live | Statement list/describe or MCP query | SQL file committed |
| Lightning Table on a topic | `scripts/verify-lightning-table.sh` proof with phase `ACTIVE` and matching `topic_name` (CLI describe, or the RTCE GET it calls) (`features/lightning-tables.md`) | Materialized-table SQL, Flink statement list, or apply exit 0 |
| Mesh claim (counts, freshness, insights, schema) | `tools/verify/check_materialized_spot.sh` live `proof.json` from a Lightning or Iceberg query (`features/materialized-spot-checks.md`) | Flink statement phase, workflow logs, broker offsets, or the committed schema file alone |
| Streaming Agent | `SHOW AGENTS` or a statement whose SQL is `CREATE AGENT` bound to the enriched table | Python under `agents/`, or SQL that was not applied |

Capture: command, exit code, stdout/stderr (redact secrets), and timestamp. For plan, keep the non-sensitive summary (adds/changes/destroys).

## Cleanup

- Remove local scratch only: `terraform -chdir=terraform` plan files you created (`tfplan`), temp logs.
- **Do not** delete proof under `artifacts/verify-confluent/`.
- **Do not** destroy Confluent environments, clusters, topics, or Flink pools as part of verification cleanup.
- Never kill unrelated `confluent` or IDE processes by name.

## Helpers

No custom binary required. Documented invocations:

```bash
# Validate + plan (declared state)
terraform -chdir=terraform init -input=false
terraform -chdir=terraform validate
terraform -chdir=terraform plan -no-color -input=false -out=tfplan

# CLI read-backs (actual state) — after apply + context select
confluent environment list
confluent kafka cluster list
confluent kafka topic list
confluent flink compute-pool list
confluent flink statement list
```

MCP: use the `confluent` server from `.cursor/mcp.json`; prefer read-only listing/describe tools.

## Rule (non-negotiable)

**Done ⇒ live check.** Before stating that a Confluent change works, run the matching feature recipe and cite its evidence. Apply success, compile success, and green builds are proxies — they do not satisfy `principle-prove-it-works` for this stack.

See also: root `VERIFICATION.md`, skills `confluent-terraform`, `confluent-cli`, `principle-prove-it-works`, `principle-sequence-verifiable-units`.
