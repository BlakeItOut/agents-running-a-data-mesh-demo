---
name: confluent-streaming-agents
description: Confluent Streaming Agents concepts and how they will be wired in this Detroit-transit repo (Flink-native agents, tools, models). Use when designing or implementing Streaming Agents on Confluent Cloud.
---

# Confluent Streaming Agents in this repo

## What they are

[Streaming Agents](https://docs.confluent.io/cloud/current/ai/streaming-agents/overview.html) are event-driven AI agents that run **natively on Flink** in Confluent Cloud. They reason over streaming rows, call tools (UDFs or MCP), and write structured results back to Kafka — without a separate agent runtime cluster.

Building blocks (Flink SQL DDL):

1. **Connection** — LLM or MCP endpoint credentials (`CREATE CONNECTION`)
2. **Model** — `CREATE MODEL` bound to a provider connection
3. **Tool** — `CREATE TOOL` wrapping a UDF or MCP connection
4. **Agent** — `CREATE AGENT ... USING MODEL ... USING PROMPT ... USING TOOLS ...`
5. **Runtime** — `AI_RUN_AGENT(...)` over an input table / stream

## How they map to Detroit transit

| Stage | Topic / table | Agent role (planned) |
| --- | --- | --- |
| Raw ingest | `detroit.transit.raw.vehicle_positions` | Observe fleet motion; detect anomalies |
| Alerts | `detroit.transit.service_alerts` | Correlate disruptions with vehicle movement |
| Enriched | `detroit.transit.enriched.vehicle_positions` | Agent or Flink SQL enrichment output |
| Products | `detroit.transit.data_products` | Publish governed products after evaluation |

Existing Python agents under `agents/` are a **repo-local orchestration pipeline** (discovery → evaluation → implementation). Confluent Streaming Agents are the **in-stream** runtime for the same product vision: declare agent logic next to the data, execute continuously on the Flink compute pool from Terraform.

## Wiring plan (this repository)

1. **Infrastructure (done in Terraform scaffold)**  
   Environment, Kafka cluster, Flink compute pool, four Detroit transit topics.

2. **Schemas**  
   Register Avro/JSON Schema subjects for raw/enriched/alerts/products (future Terraform or SR CLI). Agents consume typed tables.

3. **Flink SQL baseline**  
   Table definitions and enrichment statements (see `flink-sql` skill) before agent DDL.

4. **Streaming Agent DDL** (version-controlled under `flink/agents/`)  
   - Model `detroit_transit_llm` uses the built-in Confluent model `amazon.nova-micro` (no customer API key in git)
   - Agent `detroit_transit_live_agent` reads route windows from `detroit.transit.insight_input` (copied from enriched positions) and service alerts
   - `AI_RUN_AGENT` writes `detroit.transit.insights`
   - Route signal (`headway_gap`, `bunching`, `steady`) is the `CASE` in `07_run_vehicle_agent.sql`. A UDF `CREATE TOOL` needs a Cloud API key to upload an artifact; the Flink statement key is rejected by that API  

5. **Verification**  
   Terraform plan for infra; CLI/`SHOW` statements and MCP reads for agents, statements, and topics (`VERIFICATION.md`).

## Example shape (illustrative — do not apply secrets inline)

```sql
-- After CREATE CONNECTION / CREATE MODEL / CREATE TOOL elsewhere:
CREATE AGENT detroit_transit_enrichment_agent
USING MODEL transit_llm
USING PROMPT 'You enrich Detroit transit vehicle events and flag service-impacting anomalies. Prefer concise structured fields.'
USING TOOLS route_lookup_tool
COMMENT 'Detroit transit streaming enrichment agent'
WITH (
  'max_iterations' = '5'
);

-- Run against a streaming input (column names are illustrative)
SELECT vehicle_id, response
FROM raw_vehicle_events,
LATERAL TABLE(AI_RUN_AGENT('detroit_transit_enrichment_agent', event_payload, vehicle_id));
```

## Agent guardrails

- Prefer **read-only MCP connections** for production inspection; mutate via reviewed Terraform/SQL PRs.
- Never embed API keys in SQL committed to git — use Confluent connections / secrets.
- Keep prompts and tool allow-lists in source control; change them via PR.
- Cost: Flink CFU + model tokens — stop unused statements/agents when demos end.
