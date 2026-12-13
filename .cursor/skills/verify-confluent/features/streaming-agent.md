# Streaming Agent

Prove the Detroit Transit Live Streaming Agent is registered on the Flink pool and that `detroit.transit.insights` receives rows produced from enriched vehicle positions.

## Sub-features

- `model-describe` shows `detroit_transit_llm` with provider `CONFLUENT` and `confluent.model=amazon.nova-micro`.
- `agent-describe` shows `detroit_transit_live_agent` using that model.
- `statement-list` includes `detroit-transit-insight-input-copy` and `detroit-transit-live-insights` in phase `RUNNING`.
- `insights-consume` reads at least one JSON value from `detroit.transit.insights` whose `agent_status` is `SUCCESS` or whose `summary` is non-empty.

## How to get to it (user POV)

- Flink SQL under `flink/agents/`, deployed by `scripts/ci/deploy_streaming_agent.py` or the `streaming-agent` workflow.
- Kafka topic `detroit.transit.insights` on cluster `lkc-81owqp7`.
- Console lineage: https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage

## Driving it with confluent-cli

Preconditions:

- Environment `env-n9y8kv` selected. Flink pool `lfcp-mvx85ox`.
- Cloud API key for `confluent` login, or the Flink Statements API key from the `terraform-state` artifact for `scripts/ci/deploy_streaming_agent.py`. Do not print either secret.

- **List statements.** `confluent flink statement list --compute-pool lfcp-mvx85ox`. Stdout includes `detroit-transit-live-insights` and `detroit-transit-live-alert-insights`.
- **Describe the agent statement.** `confluent flink statement describe detroit-transit-live-insights --cloud aws --region us-east-1`. Phase is `RUNNING`.
- **Describe the model.** In the Flink shell: `DESCRIBE MODEL detroit_transit_llm;` and `SHOW AGENTS;`.
- **Consume insights.** `confluent kafka topic consume detroit.transit.insights --from-beginning --max-messages 5`. At least one value contains a `summary` string. Redact nothing in the payload; it has no credentials.
- **Proof.** Statement phase `RUNNING` plus a consumed insight row. A committed `.sql` file alone is not proof.

## Gotchas

- `system.amazon.nova-micro` is not a name `CREATE AGENT` accepts. The registered model is `detroit_transit_llm` (`provider=CONFLUENT`).
- `TUMBLE` on `detroit.transit.enriched.vehicle_positions` fails because `event_ts` is not a rowtime attribute. Windows run on `detroit.transit.insight_input`.
- A 1-minute window does not close until a later `event_ts` moves the watermark. One poll fills a window. The next poll closes it.
- `CREATE TOOL` needs a Flink UDF artifact upload, and that API rejects the Flink statement key (Cloud API key required). The live agent has no `USING TOOLS` clause. The route signal is the `CASE` in `07_run_vehicle_agent.sql`.
- Do not `terraform apply` the whole module to create these topics. `flink-statements` would also change enriched `retention.ms` (BACKLOG item 20). Import the two agent topics first. See `terraform/insights_topic.tf`.
