# Lightning Tables and Streaming Agents

Prove a Lightning Table or a Confluent Streaming Agent is bound to `detroit.transit.enriched.vehicle_positions`. A Flink materialized table and a Flink statement list do not prove either product. This repo ships the Lightning Table; the agent sub-feature is the read-back to use before any `CREATE AGENT` claim.

## Sub-features

- `lightning-list` lists RTCE topics for the Detroit cluster.
- `lightning-describe` shows phase `ACTIVE` and `spec.topic_name` = `detroit.transit.enriched.vehicle_positions`.
- `agent-show` lists Flink agents (`SHOW AGENTS` or a statement whose SQL is `CREATE AGENT`) whose input is the enriched table. An empty list means no Streaming Agent is live.

## How to get to it (user POV)

- Confluent CLI, environment `env-n9y8kv`, cluster `lkc-81owqp7` (AWS `us-east-1`).
- Cloud Console: cluster → Lightning Tables, or the topic Settings tab. Status badge must read Active.
- Streaming Agents, when one exists: Flink SQL workspace `SHOW AGENTS` on `detroit-transit-flink-pool`.

## Driving it with confluent-cli

Preconditions:

- Cloud API key exported as `CONFLUENT_CLOUD_API_KEY` / `CONFLUENT_CLOUD_API_SECRET`.
- CLI new enough to include `confluent rtce` (Lightning Tables / RTCE).
- The enriched topic exists. Lightning Tables require a registered Avro, Protobuf, or JSON schema on that topic.

- **List Lightning Tables.** Run `confluent rtce rtce-topic list --environment env-n9y8kv --cluster lkc-81owqp7`. Stdout includes `detroit.transit.enriched.vehicle_positions` when one is enabled.
- **Describe the enriched table.** Run `scripts/verify-lightning-table.sh --environment env-n9y8kv --cluster lkc-81owqp7`. Exit `0` only when `proof.json` has `phase` = `ACTIVE` and the expected topic. Save `artifacts/verify-confluent/lightning-tables/proof.json`. CLI v4 `rtce describe` needs an email login. When that login is absent and `CONFLUENT_CLOUD_API_KEY` is set, the script reads `GET /rtce/v1/rtce-topics/{topic}` (the call behind `confluent rtce rtce-topic describe`) and records that command in `proof.json`.
- **Streaming Agent (separate claim).** Run `confluent flink statement list --compute-pool lfcp-mvx85ox` and describe any statement whose SQL contains `CREATE AGENT` and the enriched table name, or run `SHOW AGENTS` in the Flink shell. No such row ⇒ do not claim a Streaming Agent.
- **Proof.** Lightning claim: describe phase `ACTIVE` on the enriched topic. Agent claim: a live agent row bound to that table. Either proof is one product, not both.

## Gotchas

- `CREATE OR ALTER MATERIALIZED TABLE` is not a Lightning Table. Do not cite `flink/sql/03_enrich_vehicle_positions.sql` or statement phase `RUNNING` / `COMPLETED` as this proof.
- Enabling bills CCU-hours on BUDGET.md line B3. Do not enable extra topics to "see if it works."
- Phase `PENDING` or `PROVISIONING` is not done. `FAILED` includes `error_message` (often a missing schema).
- Phase `ACTIVE` does not mean SQL works. On 2026-12-14 the enriched Lightning Table was Active and the SQL preview failed: changelog mode `retract` is unsupported. Only append and upsert are. The Messages view is not a query. See `features/materialized-spot-checks.md`.
- Terraform apply exit 0 is not the proof; run the describe read-back after apply. The provider waits for `ACTIVE`, and the script checks the same fact independently.
- Do not `confluent rtce rtce-topic delete` as verification cleanup. Teardown uses `terraform destroy` after submission.
