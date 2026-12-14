# Confluent verification map (Detroit transit)

Maintained source for proving Confluent Cloud behavior in this repo. Read this index, then drive the matching feature file.

## Baseline preconditions

- Working tree includes `terraform/` Detroit-transit scaffold and `.cursor/mcp.json`.
- `CONFLUENT_CLOUD_API_KEY` / `CONFLUENT_CLOUD_API_SECRET` set (real Cloud API keys).
- For cloud read-backs: Confluent CLI logged in / keys accepted; environment context selectable.
- For MCP features: Cursor can start `@confluentinc/mcp-confluent` with `.cursor/mcp-confluent.yaml` placeholders resolved.
- Expected display names: environment `detroit-transit-mesh`, cluster `detroit-transit-cluster`, Flink pool `detroit-transit-flink-pool`.
- Expected topics: `detroit.transit.raw.vehicle_positions`, `detroit.transit.enriched.vehicle_positions`, `detroit.transit.service_alerts`, `detroit.transit.data_products`.
- Never use `terraform apply` success alone as proof. Never destroy cloud resources to "reset" a verify run.

## Driving conventions

- Start from doctor in `../SKILL.md` unless a feature says otherwise.
- Prefer read-only CLI and MCP. Mutations only with explicit human request, then re-prove with reads.
- Treat every command as literal; keep topic names and flags unchanged.
- Redact API secrets from artifacts pasted into chat or PRs.
- Record feature ID and harness (terraform / cli / mcp) with every artifact under `artifacts/verify-confluent/<feature>/`.

## Proof and skip reporting

- Capture the check and the resulting live output, not only "exit 0".
- Terraform proof includes validate and a plan summary (resource counts / empty plan).
- CLI proof includes command, stdout, stderr, exit code.
- MCP proof includes tool name and returned resource identities (ids/names).
- If credentials or CLI are missing, report failure with the unmet precondition — do not mark the feature verified via HCL inspection alone.

## Feature entry contract

Each feature file: H1, one paragraph, then exactly four H2s — `Sub-features`, `How to get to it (user POV)`, `Driving it with <harness>`, `Gotchas`.

## Features

- [Terraform validate and plan](./terraform-plan.md) — declared state and diffs.
- [Environment and Kafka cluster](./environment-cluster.md) — live env/cluster identity.
- [Detroit transit topics](./topics.md) — four topic read-backs.
- [Flink compute pool and statements](./flink.md) — pool and statement inventory.
- [Lightning Tables](./lightning-tables.md) — RTCE topic phase on the enriched stream. Statement list alone is not this proof.
- [Materialized table spot checks](./materialized-spot-checks.md) — row counts, freshness, insights presence, and schema conformance by querying Lightning Tables now and Iceberg once Tableflow is live.
- [Streaming Agent](./streaming-agent.md) — Detroit Transit Live agent, model, and insights topic.
- [Confluent MCP queries](./mcp-queries.md) — IDE/agent live reads via MCP.
