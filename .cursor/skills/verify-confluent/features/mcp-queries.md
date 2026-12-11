# Confluent MCP queries

Prove an agent can read live Confluent state through the official MCP server configured in this repo.

## Sub-features

- `mcp-config` confirms `.cursor/mcp.json` points at `@confluentinc/mcp-confluent` and `.cursor/mcp-confluent.yaml`.
- `mcp-env` lists or describes the Detroit transit environment.
- `mcp-topics` lists topics including the four Detroit transit names.
- `mcp-flink` reads compute pool (and statements when configured).

## How to get to it (user POV)

- Cursor / Grok Build with the `confluent` MCP server enabled and env placeholders resolved from the shell or secrets.

## Driving it with mcp-confluent

Preconditions:

- Doctor: keys and endpoints for the blocks you need (at least `confluent_cloud`; Kafka/Flink as required) are set — see `.env.example`.
- MCP server starts without parse errors on `${VAR}` interpolation.

- **Config presence.** Confirm `.cursor/mcp.json` args include `--config` `.cursor/mcp-confluent.yaml` and env placeholders (not raw secrets in git).
- **Cloud read.** Invoke an MCP tool that lists environments or describes clusters; result includes `detroit-transit-mesh` / `detroit-transit-cluster` (or current tfvars names).
- **Topic read.** Invoke topic list/describe; result includes all four `detroit.transit.*` topics.
- **Flink read.** When `FLINK_*` vars are set, invoke compute-pool (or equivalent) read; result includes `detroit-transit-flink-pool`.
- **Proof.** Record tool names and returned ids/names in `artifacts/verify-confluent/mcp-queries/session.md`. Secrets must not appear.

## Gotchas

- Unresolved `${VAR}` fails MCP startup — that is a failed proof, not a skip.
- MCP write/mutate tools do not satisfy this feature; use reads.
- If MCP cannot run in the current agent environment, say so and fall back to CLI features — do not claim MCP verification.
