# Environment and Kafka cluster

Prove the Detroit transit environment and Kafka cluster exist in the live Confluent Cloud account with the expected display names.

## Sub-features

- `env-list` finds `detroit-transit-mesh` (or overridden `environment_name`).
- `env-use` selects that environment for subsequent CLI calls.
- `cluster-list` finds `detroit-transit-cluster`.
- `cluster-describe` shows cloud, region, and id matching Terraform outputs.

## How to get to it (user POV)

- Confluent CLI after login / API key auth.
- Or MCP environment/cluster list tools (see `mcp-queries.md`).

## Driving it with confluent-cli

Preconditions:

- Infrastructure has been applied at least once (or you are proving absence — then expect missing names and fail the "exists" claim).
- `confluent` on `PATH`; doctor keys valid.

- **List environments.** Run `confluent environment list`. Stdout includes display name `detroit-transit-mesh` and an `env-` id.
- **Select environment.** Run `confluent environment use <env-id>`. Exit `0`.
- **List clusters.** Run `confluent kafka cluster list`. Stdout includes `detroit-transit-cluster` and an `lkc-` id.
- **Describe cluster.** Run `confluent kafka cluster describe <lkc-id>`. Bootstrap/rest endpoints present; save non-secret fields to `artifacts/verify-confluent/environment-cluster/describe.txt`.
- **Proof.** Live ids/names match `terraform output quick_start_info` (or plan-time expectations). Mismatch ⇒ not done.

## Gotchas

- Wrong org or login shows empty lists — do not invent success from Terraform state.
- Display name overrides in tfvars change the expected strings; read variables before asserting defaults.
