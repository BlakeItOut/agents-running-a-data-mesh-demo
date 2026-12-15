# Streamhouse Builders Day 2026 submission

**Submit hold (Blake, 1:22 PM PT Dec 13, 2026).** No agent submits this form. This file is package staging. The finish line is a complete, verified, unsubmitted package. The form submit waits for Blake's explicit go via Atlas. Teardown waits until after that submit.

Form values for the Streamhouse Builders Day entry. The field list adds job title, company, and work email to [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md).

Checked on 2026-12-13. Declared files are from `main` `232876096732890f1d2de1887e6d7d9e86b7caba`. Deadline is Sun Dec 13, 2026, 11:59 PM PST.

A value is filled only when a live read or a live readback artifact from this date produced it. Anything else is `UNVERIFIED` with the reason.

## Public repo link

| | |
| --- | --- |
| Status | verified |
| Value | https://github.com/BlakeItOut/agents-running-a-data-mesh-demo |

`gh repo view` on 2026-12-13T15:06:50Z reported visibility PUBLIC and isPrivate false. HTTP status for that URL was 200.

## Streaming Agents and Lightning Tables

Both are in use.

### Streaming Agents

| | |
| --- | --- |
| Status | verified |
| Used | yes |

Evidence from `GET` of the Flink statements API at 2026-12-13T15:07:17Z. Page size 100. 20 statements. No further page.

- `detroit-transit-create-llm-model` phase `COMPLETED`, `sql_kind` `CREATE_MODEL`. The statement text is `CREATE MODEL IF NOT EXISTS detroit_transit_llm`.
- `detroit-transit-create-live-agent` phase `COMPLETED`, `sql_kind` `CREATE_AGENT`. The statement text begins `CREATE AGENT detroit_transit_live_agent` and names model `detroit_transit_llm`.
- `detroit-transit-live-insights` phase `RUNNING`, `sql_kind` `INSERT_INTO`. The statement text contains `AI_RUN_AGENT` and `'detroit_transit_live_agent'`.
- `detroit-transit-live-alert-insights` phase `RUNNING`, `sql_kind` `INSERT_INTO`. The statement text contains `AI_RUN_AGENT` and `'detroit_transit_live_agent'`.

Declared copies on `main` are [flink/agents/01_create_model.sql](flink/agents/01_create_model.sql), [flink/agents/03_create_agent.sql](flink/agents/03_create_agent.sql), [flink/agents/07_run_vehicle_agent.sql](flink/agents/07_run_vehicle_agent.sql), and [flink/agents/09_run_alert_agent.sql](flink/agents/09_run_alert_agent.sql). Those files landed in PR #87.

| Statement | Phase | sql_kind |
| --- | --- | --- |
| `detroit-transit-create-live-agent` | COMPLETED | CREATE_AGENT |
| `detroit-transit-create-llm-model` | COMPLETED | CREATE_MODEL |
| `detroit-transit-dim-gtfs-routes` | COMPLETED | CREATE_TABLE |
| `detroit-transit-dim-gtfs-routes-view` | COMPLETED | CREATE_VIEW |
| `detroit-transit-dim-gtfs-stops` | COMPLETED | CREATE_TABLE |
| `detroit-transit-dim-gtfs-stops-view` | COMPLETED | CREATE_VIEW |
| `detroit-transit-drop-insight-input` | COMPLETED | DROP_TABLE |
| `detroit-transit-drop-live-agent` | COMPLETED | DROP_AGENT |
| `detroit-transit-enrich-vehicle-positions` | COMPLETED | CREATE_OR_ALTER_MATERIALIZED_TABLE |
| `detroit-transit-enriched-vehicle-positions` | COMPLETED | CREATE_TABLE |
| `detroit-transit-insight-input-copy` | RUNNING | INSERT_INTO |
| `detroit-transit-insight-input-table` | COMPLETED | CREATE_TABLE |
| `detroit-transit-insights-table` | COMPLETED | CREATE_TABLE |
| `detroit-transit-live-alert-insights` | RUNNING | INSERT_INTO |
| `detroit-transit-live-insights` | RUNNING | INSERT_INTO |
| `detroit-transit-raw-vehicle-positions` | COMPLETED | CREATE_TABLE |
| `detroit-transit-raw-vehicle-positions-view` | COMPLETED | CREATE_VIEW |
| `detroit-transit-service-alerts-table` | COMPLETED | CREATE_TABLE |
| `detroit-transit-service-alerts-typed-view` | COMPLETED | CREATE_VIEW |
| `detroit-transit-tumble-probe` | FAILED |  |

`detroit-transit-tumble-probe` is phase `FAILED`. Its `sql_kind` was empty in the list response. It is not the form query.

### Lightning Tables

| | |
| --- | --- |
| Status | verified at 2026-12-13T14:47:52Z |
| Used | yes |

`GET /rtce/v1/rtce-topics/detroit.transit.enriched.vehicle_positions?environment=env-n9y8kv&spec.kafka_cluster=lkc-81owqp7` returned phase `ACTIVE` at 2026-12-13T14:47:52Z. The body is the `lightning-table-readback` artifact `16679724824` from run [49123623907](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49123623907). `status.phase` is `ACTIVE`. `error_message` is null. Topic `detroit.transit.enriched.vehicle_positions`. Environment `env-n9y8kv`. Cluster `lkc-81owqp7`.

The terraform-state artifact `16678817591` (created 2026-12-13T14:25:08Z) contains `confluent_rtce_topic.enriched_vehicle_positions` with id `env-n9y8kv/lkc-81owqp7/detroit.transit.enriched.vehicle_positions`. No `lightning*.tf` file is on `main` `2328760`.

This session's repeat of that GET with the Flink API key and with the Kafka API key returned HTTP 401. `gh workflow run` returned HTTP 403, so the Cloud API key on the runner was not reused here. The phase after 14:47:52Z was not read again.

## Connectors

| | |
| --- | --- |
| Status | verified for the Kafka Connect path. The Cloud managed-connector list is UNVERIFIED. |

Kafka REST `GET /kafka/v3/clusters/lkc-81owqp7/connectors` on `https://lkc-81owqp7.us-east-1.aws.public.confluent.cloud` returned HTTP 404 at 2026-12-13T15:07Z. Body: `{"error_code":404,"message":"HTTP 404 Not Found"}`.

`terraform/` on `main` has no `confluent_connector` resource.

Live topic names from `GET /kafka/v3/clusters/lkc-81owqp7/topics` in the same window:

- `detroit.transit.data_products`
- `detroit.transit.dim.gtfs_routes`
- `detroit.transit.dim.gtfs_stops`
- `detroit.transit.enriched.vehicle_positions`
- `detroit.transit.insight_input`
- `detroit.transit.insights`
- `detroit.transit.ops.events`
- `detroit.transit.raw.vehicle_positions`
- `detroit.transit.service_alerts`
- `detroit_transit_dim_gtfs_routes_typed`
- `detroit_transit_dim_gtfs_stops_typed`
- `detroit_transit_raw_vehicle_positions_typed`
- `detroit_transit_service_alerts_typed`

Paste this description.

- No connector was returned by the Kafka Connect path. That path 404s.
- DDOT GTFS-RT poller [ingest/ddot_gtfsrt/](ingest/ddot_gtfsrt/) writes Kafka when the workflow passes `--sink kafka`. [.github/workflows/ingest-pollers.yml](.github/workflows/ingest-pollers.yml) does that. The scheduled default feed is `vehicles` on `detroit.transit.raw.vehicle_positions`. [ingest/ddot_gtfsrt/ddot_gtfsrt/topics.py](ingest/ddot_gtfsrt/ddot_gtfsrt/topics.py) maps alerts to `detroit.transit.service_alerts`. The live topic list has no `detroit.transit.raw.trip_updates`.
- GTFS static publisher [tools/dimensions/publish_gtfs_dims.py](tools/dimensions/publish_gtfs_dims.py) writes `detroit.transit.dim.gtfs_routes` and `detroit.transit.dim.gtfs_stops`. Both topics are in the live list.
- Open311 poller [ingest/open311/](ingest/open311/) runs `--sink file` in that workflow. `detroit.civic.raw.open311_requests` is not in the live topic list.

UNVERIFIED. `GET https://api.confluent.cloud/connect/v1/environments/env-n9y8kv/clusters/lkc-81owqp7/connectors` was not called. The Flink and Kafka keys are HTTP 401 on `api.confluent.cloud`, and workflow dispatch is HTTP 403 from this runner. A managed connector that exists only on that API would not show up in the Kafka Connect 404.

## Flink query

| | |
| --- | --- |
| Status | verified |

Statement `detroit-transit-enrich-vehicle-positions`. `GET` `spec.statement` returned HTTP 200 at 2026-12-13T21:22:40Z. Phase `COMPLETED`. `status.traits.sql_kind` is `CREATE_OR_ALTER_MATERIALIZED_TABLE`. `status.end_time` is `2026-12-13T15:32:39.837709235Z`. Compute pool `lfcp-mvx85ox`.

SHA-256 of `spec.statement` is `1f2d5d336ef646edc72004843bb85dfb3747805f1bbc2af996d7a0398b846a9a` (1999 bytes, no trailing newline). The bytes are in [submission/evidence/enrich-statement.live.sql](submission/evidence/enrich-statement.live.sql). They differ from [flink/sql/03_enrich_vehicle_positions.sql](flink/sql/03_enrich_vehicle_positions.sql). The fence is the live statement.

Paste the fence.

<!-- submission-flink-query -->
```sql
CREATE OR ALTER MATERIALIZED TABLE `detroit.transit.enriched.vehicle_positions` (
  `key` BYTES,
  `vehicle_id` STRING,
  `trip_id` STRING,
  `route_id` STRING,
  `route_short_name` STRING,
  `route_long_name` STRING,
  `route_color` STRING,
  `stop_id` STRING,
  `stop_name` STRING,
  `stop_lat` DOUBLE,
  `stop_lon` DOUBLE,
  `latitude` DOUBLE,
  `longitude` DOUBLE,
  `bearing` DOUBLE,
  `speed` DOUBLE,
  `current_status` STRING,
  `agency_id` STRING,
  `entity_id` STRING,
  `feed_timestamp` BIGINT,
  `ingest_ts` STRING,
  `event_ts` TIMESTAMP_LTZ(3),
  `enriched_ts` TIMESTAMP_LTZ(3)
) AS
SELECT
  CAST(COALESCE(v.`vehicle_id`, v.`entity_id`, v.`key`) AS BYTES) AS `key`,
  v.`vehicle_id`,
  v.`trip_id`,
  v.`route_id`,
  COALESCE(r.`route_short_name`, c.`route_short_name`) AS `route_short_name`,
  COALESCE(r.`route_long_name`, c.`route_long_name`) AS `route_long_name`,
  COALESCE(r.`route_color`, c.`route_color`) AS `route_color`,
  COALESCE(v.`stop_id`, c.`stop_id`) AS `stop_id`,
  COALESCE(s.`stop_name`, c.`stop_name`) AS `stop_name`,
  COALESCE(s.`stop_lat`, c.`stop_lat`) AS `stop_lat`,
  COALESCE(s.`stop_lon`, c.`stop_lon`) AS `stop_lon`,
  v.`latitude`,
  v.`longitude`,
  v.`bearing`,
  v.`speed`,
  v.`current_status`,
  v.`agency_id`,
  v.`entity_id`,
  v.`feed_timestamp`,
  v.`ingest_ts`,
  COALESCE(
    TO_TIMESTAMP_LTZ(v.`timestamp`, 0),
    TO_TIMESTAMP_LTZ(v.`feed_timestamp`, 0)
  ) AS `event_ts`,
  TO_TIMESTAMP_LTZ(v.`feed_timestamp`, 0) AS `enriched_ts`
FROM `detroit.transit.raw.vehicle_positions` AS v
LEFT JOIN `detroit.transit.dim.gtfs_routes` AS r
  ON v.`route_id` = r.`route_id`
LEFT JOIN `detroit_transit_dim_gtfs_route_stop_cell_typed` AS c
  ON c.`key` = CONCAT(
    v.`route_id`,
    '|',
    CAST(CAST(ROUND(v.`latitude` * 1000) AS BIGINT) AS STRING),
    '|',
    CAST(CAST(ROUND(v.`longitude` * 1000) AS BIGINT) AS STRING)
  )
LEFT JOIN `detroit.transit.dim.gtfs_stops` AS s
  ON v.`stop_id` = s.`stop_id`
WHERE v.`is_deleted` IS DISTINCT FROM TRUE;
```

## Schema

| | |
| --- | --- |
| Status | verified as the parsed subject document from 2026-12-13T15:03:17Z. The raw registry string was not retained. |

Subject `detroit.transit.enriched.vehicle_positions-value`. Version 1. Schema id 100001. Type `AVRO`. Compatibility on the subject read was null. Global compatibility on that read was `BACKWARD`. Schema Registry cluster `lsrc-yoxm98j`, endpoint `https://psrc-4m2v5xk.us-east-1.aws.confluent.cloud`, package `ADVANCED`.

Source is the `schema-registry/subjects.json` file in artifact `16680293420` from run [49125138662](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49125138662) (reconcile on PR #92 at 2026-12-13T15:03:17Z). `scripts/ci/schema_registry_readback.py` on that branch parses the registry `schema` string with `json.loads` before writing the artifact. This fence is `json.dumps` of that object with indent 2. It matches [submission/evidence/enriched-vehicle-positions-value.avsc](submission/evidence/enriched-vehicle-positions-value.avsc). The same JSON object matches `schemas/registry/enriched-vehicle-positions.avsc` on the PR #92 branch. That file is not on `main`.

A second `GET` of `/subjects/detroit.transit.enriched.vehicle_positions-value/versions/latest` was not made in this session. The Flink and Kafka keys received HTTP 401 from that host. Workflow dispatch received HTTP 403.

Paste the fence. Leave [flink/sql/02b_create_enriched_vehicle_positions.sql](flink/sql/02b_create_enriched_vehicle_positions.sql) unused. That file declares `key` as `STRING`.

<!-- submission-schema -->
```json
{
  "type": "record",
  "name": "detroit_transit_enriched_vehicle_positions_value",
  "namespace": "org.apache.flink.avro.generated.record",
  "fields": [
    {
      "name": "key",
      "type": [
        "null",
        "bytes"
      ],
      "default": null
    },
    {
      "name": "vehicle_id",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "trip_id",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "route_id",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "route_short_name",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "route_long_name",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "route_color",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "stop_id",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "stop_name",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "stop_lat",
      "type": [
        "null",
        "double"
      ],
      "default": null
    },
    {
      "name": "stop_lon",
      "type": [
        "null",
        "double"
      ],
      "default": null
    },
    {
      "name": "latitude",
      "type": [
        "null",
        "double"
      ],
      "default": null
    },
    {
      "name": "longitude",
      "type": [
        "null",
        "double"
      ],
      "default": null
    },
    {
      "name": "bearing",
      "type": [
        "null",
        "double"
      ],
      "default": null
    },
    {
      "name": "speed",
      "type": [
        "null",
        "double"
      ],
      "default": null
    },
    {
      "name": "current_status",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "agency_id",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "entity_id",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "feed_timestamp",
      "type": [
        "null",
        "long"
      ],
      "default": null
    },
    {
      "name": "ingest_ts",
      "type": [
        "null",
        "string"
      ],
      "default": null
    },
    {
      "name": "event_ts",
      "type": [
        "null",
        {
          "type": "long",
          "logicalType": "timestamp-millis"
        }
      ],
      "default": null
    },
    {
      "name": "enriched_ts",
      "type": [
        "null",
        {
          "type": "long",
          "logicalType": "timestamp-millis"
        }
      ],
      "default": null
    }
  ]
}
```

## Stream lineage

| | |
| --- | --- |
| Status | export verified. Console image not captured. |
| Form link until the image exists | https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/main/submission/lineage-export.json |
| Drop-in image | `docs/evidence/lineage/stream-lineage.png` |

Paste the export URL until the png is on `main`. Then paste https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/main/docs/evidence/lineage/stream-lineage.png. Navigation and the required nodes are in [submission/LINEAGE.md](submission/LINEAGE.md).

`GET https://api.confluent.cloud/catalog/v1/lineage` returned HTTP 404 `route_not_found` on 2026-12-13. `GET https://api.confluent.cloud/catalog/v1/lineage/graph` returned the same 404.

The Schema Registry catalog host returned HTTP 401 to the Flink key and the Kafka key. That path is not a confirmed 404.

## App screenshot

| | |
| --- | --- |
| Status | image committed. Paste the raw URL once this commit is on `main`. |
| UI | [ui/index.html](ui/index.html). Four regions: prompt bar, map, current-state board, opportunity feed. |
| Desktop | [docs/evidence/ui/app-screenshot-desktop.png](docs/evidence/ui/app-screenshot-desktop.png) |
| Mobile | [docs/evidence/ui/app-screenshot-mobile.png](docs/evidence/ui/app-screenshot-mobile.png) |
| Form link | https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/main/docs/evidence/ui/app-screenshot-desktop.png |
| Data on the screen | Public DDOT GTFS-RT joined in this process. The amber line says the page does not read Kafka topic `detroit.transit.enriched.vehicle_positions`. |
| Look | Dark restyle of the same page. The desktop and mobile files above were recaptured from that UI. Same four regions. Same amber source line. |

The scan page labels its source. The amber line says the pins are the public DDOT GTFS-RT feed, not a consume of Kafka topic `detroit.transit.enriched.vehicle_positions`. The images are from PR #106.

## Job title

UNVERIFIED. `GET https://api.confluent.cloud/iam/v2/users` was not completed. The Flink API key and the Kafka API key returned HTTP 401. `gh workflow run` returned HTTP 403, so the Cloud API key stored as a GitHub secret was not available in this runner. Terraform state has no job title. The public repo has no job title for the Confluent Cloud account.

## Company

UNVERIFIED. The job title calls returned HTTP 401 and HTTP 403. No company field came back. The environment display name `detroit-transit-mesh` was left out of this field.

## Work email

UNVERIFIED. IAM, the organization API, and terraform state returned no email for the Confluent Cloud account.

## Field checklist

| Field | Value source | Verification |
| --- | --- | --- |
| Public repo link | `gh repo view` and HTTP GET of the GitHub URL at 2026-12-13T15:06:50Z | verified |
| Streaming Agents | Flink statements `GET` at 2026-12-13T15:07:17Z. `CREATE_AGENT` completed. Two `AI_RUN_AGENT` statements running. Files under `flink/agents/` on `main` (PR #87). | verified |
| Lightning Tables | RTCE `GET` artifact at 2026-12-13T14:47:52Z, phase `ACTIVE`. Resource present in terraform state artifact `16678817591`. No `.tf` on `main`. Not re-read after 14:47:52Z. | verified at 14:47:52Z |
| Connectors, Kafka Connect path | Kafka REST connectors `GET` HTTP 404 at 2026-12-13T15:07Z. Poller and dim publisher files on `main`. Live topic list from the same window. | verified |
| Connectors, Cloud managed list | `GET /connect/v1/environments/env-n9y8kv/clusters/lkc-81owqp7/connectors` not called | UNVERIFIED |
| Flink query | `spec.statement` of `detroit-transit-enrich-vehicle-positions` at 2026-12-13T21:22:40Z. SHA-256 `1f2d5d336ef646edc72004843bb85dfb3747805f1bbc2af996d7a0398b846a9a`. | verified |
| Schema | Parsed subject `detroit.transit.enriched.vehicle_positions-value` version 1 id 100001 from run 49125138662 at 2026-12-13T15:03:17Z. Raw `schema` string was not stored. | verified parsed document. Raw string not retained. |
| Stream lineage link | Declared export [submission/lineage-export.json](submission/lineage-export.json). Catalog route `https://api.confluent.cloud/catalog/v1/lineage` HTTP 404. | verified. This is the link to paste. |
| Stream lineage screenshot | Catalog route still HTTP 404. Drop-in path `docs/evidence/lineage/stream-lineage.png`. Navigation in [submission/LINEAGE.md](submission/LINEAGE.md). | staged. Image not captured. |
| App screenshot | [docs/evidence/ui/app-screenshot-desktop.png](docs/evidence/ui/app-screenshot-desktop.png) from PR #106. Dark restyle recaptured at the same path. | image committed. Raw `main` URL after this lands. Kafka topic not read. |
| Job title | No IAM user payload | UNVERIFIED |
| Company | No IAM or organization payload | UNVERIFIED |
| Work email | No Confluent account email in any live payload | UNVERIFIED |
| Business-problem paragraph | Blake approved the polished wording with Atlas | verified character-for-character |

## Business-problem paragraph

The business problem we are solving is the classic one: limited resources, and the need to produce the maximum benefit for the greatest number of individuals by making the right strategic decisions at the city scale — specifically Detroit. The people of Detroit would benefit, and likely the people of Michigan as well. The benefit would be a better quality of life through better utilization of resources
