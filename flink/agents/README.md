# Detroit Transit Live Streaming Agent

Flink SQL for the Confluent Streaming Agent that reads enriched DDOT positions and service alerts and writes operator summaries to `detroit.transit.insights`.

Catalog `detroit-transit-mesh`. Database `detroit-transit-cluster`. Pool `lfcp-mvx85ox`.

## Statements

| File | Statement | Success phase |
| --- | --- | --- |
| `01_create_model.sql` | `detroit_transit_llm` on `amazon.nova-micro` | COMPLETED |
| `02_drop_agent.sql` | drop `detroit_transit_live_agent` | COMPLETED |
| `03_create_agent.sql` | create the agent | COMPLETED |
| `04_create_insight_input.sql` | watermarked upsert of the latest position per vehicle | COMPLETED |
| `05_copy_enriched.sql` | enriched positions into that upsert | RUNNING |
| `06_create_insights.sql` | insight sink | COMPLETED |
| `07_run_vehicle_agent.sql` | 1-minute route windows into the agent | RUNNING |
| `08_create_alerts_view.sql` | JSON view over inferred alert bytes | COMPLETED |
| `09_run_alert_agent.sql` | service-alert rows into the agent | RUNNING |

The model is a Confluent system model. No LLM key is stored in git.

`event_ts` on the enriched materialized table is not a rowtime attribute, so `TUMBLE` cannot run on it directly. The copy table declares the watermark. One poll lands in a 1-minute window. The next poll, or any later `event_ts`, closes that window and calls the model once per route.

The route signal is computed in SQL before the model sees the row:

- `bunching`: 3 or more vehicles, at least one stop id, and fewer distinct stops than vehicles
- `headway_gap`: one vehicle on the route in the window
- `steady`: anything else, including several vehicles with no stop id

The summary must not add stops or counts that are not in that JSON.

## Deploy

Load Flink credentials from the private `terraform-state` artifact (do not print them), then:

```bash
python3 scripts/ci/deploy_streaming_agent.py --recreate detroit-transit-insight-input-copy
```

Or `gh workflow run streaming-agent.yml`. That workflow does not run `terraform apply`.

## Stop

Stopping these three statements ends model and copy spend:

```bash
confluent flink statement delete detroit-transit-live-insights --force
confluent flink statement delete detroit-transit-live-alert-insights --force
confluent flink statement delete detroit-transit-insight-input-copy --force
```

Plan line **B2** (Streaming Agents), cap $80. `amazon.nova-micro` is the smallest built-in text model. Calls are one per route per closed window, plus one per alert header. The ingest poller cron is every 30 minutes, so a quiet cluster does not call the model.

## Topics

`detroit.transit.insight_input` and `detroit.transit.insights` are declared in `terraform/insights_topic.tf` as compact upsert topics. Flink creates them. Import before any apply. See that file. Do not add them to `terraform/topics.tf`. That path triggers `flink-statements`, which applies the enriched retention drift in BACKLOG item 20.

## Live read-back (2026-12-13)

Statements `detroit-transit-insight-input-copy`, `detroit-transit-live-insights`, and `detroit-transit-live-alert-insights` were `RUNNING`. `SHOW`/`DESCRIBE` is in the deploy log for this change.

One DDOT poll (`python3 -m ddot_gtfsrt --once --sink kafka --feeds vehicles,alerts`) logged `records=96` vehicles and `records=2` alerts at `2026-12-13T14:34:23Z`. Raw vehicle retained count moved from 215 to 311. Service alerts retained count moved from 0 to 2. Enriched retained count moved from 223 to 319. `detroit.transit.insights` then held new rows.

A consume of the insight log end (76 decoded records) was entirely `agent_status=SUCCESS`. Counts in that sample: `headway_gap` 32, `steady` 30, `bunching` 12, `service_summary` 2. Examples:

- Route 31 Mack, window `2026-12-13 14:32:00`, signal `headway_gap`, summary `One vehicle observed on the Mack route in the one-minute window.`
- Alert `WB #2 & SB #67 Downtown Detours`, summary `Downtown detours for WB #2 and SB #67 due to construction.`
- Alert `#30 Livernois Detour & Reroute`, summary `Detour and reroute in effect for #30 Livernois due to construction.`

An earlier window (`2026-12-12 21:16`) was classified before `stop_count = 0` was excluded from bunching. Those changelog records can still be in the compacted log. The `CASE` in `07_run_vehicle_agent.sql` now requires `stop_count >= 1` for `bunching`.

Stream Lineage URL: https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage

Graph export: [lineage.json](lineage.json). The console PNG is still the human screenshot task.

## Tool upload

`CREATE TOOL` needs a UDF JAR in the Confluent artifact API. That API returns 401 for the Flink statement key and asks for a Cloud API key. The live agent does not use `USING TOOLS`. The classifier the model is told to trust is the `CASE` expression in `07_run_vehicle_agent.sql`.
