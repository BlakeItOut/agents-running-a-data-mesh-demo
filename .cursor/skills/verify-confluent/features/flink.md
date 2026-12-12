# Flink compute pool and statements

Prove the Detroit transit Flink compute pool is present (and optionally inventory statements).

## Sub-features

- `pool-list` finds `detroit-transit-flink-pool`.
- `pool-describe` shows id (`lfcp-…`), region, and status.
- `statement-list` lists Flink statements in the environment (may be empty early on).
- `statement-describe` inspects a named statement when Streaming Agents / SQL are deployed.

## How to get to it (user POV)

- CLI Flink commands with the same environment as the Kafka cluster.
- MCP Flink tools when the `flink:` block in `.cursor/mcp-confluent.yaml` is populated.

## Driving it with confluent-cli

Preconditions:

- Environment selected; Flink enabled in the environment (Stream Governance / Flink available in region).
- After apply: pool created by `terraform/flink.tf`.

- **List pools.** Run `confluent flink compute-pool list`. Stdout includes `detroit-transit-flink-pool`.
- **Describe pool.** Run `confluent flink compute-pool describe <lfcp-id>`. Status indicates the pool is usable (e.g. `PROVISIONED`). Save to `artifacts/verify-confluent/flink/pool.txt`.
- **List statements.** Run `confluent flink statement list`. Exit `0`. Empty list is OK before SQL/agents ship; document emptiness in the artifact.
- **Proof.** Pool display name and id align with `terraform output flink_compute_pool_id`. Statement claims require a matching list/describe row — not merely a `.sql` file in git.

## Gotchas

- Region mismatch between cluster and pool breaks Flink SQL against cluster topics.
- CFU costs continue while statements run; listing is enough for infra proof — do not start statements just to verify the pool.
