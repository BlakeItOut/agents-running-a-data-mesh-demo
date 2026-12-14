# Stream Lineage evidence

The form link is the raw URL of [lineage-export.json](lineage-export.json).

https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/main/submission/lineage-export.json

That file is the declared graph. Each node and edge names the file that declares it. Checked against `main` `232876096732890f1d2de1887e6d7d9e86b7caba`.

## Why this is the form link

`GET https://api.confluent.cloud/catalog/v1/lineage` returned HTTP 404 on 2026-12-13. The body is `route_not_found` / `Route not found`. The same status came back with the Flink API key and with no Authorization header. `GET https://api.confluent.cloud/catalog/v1/lineage/graph` returned the same 404. The response is in [evidence/catalog-lineage-404.json](evidence/catalog-lineage-404.json).

`GET https://psrc-4m2v5xk.us-east-1.aws.confluent.cloud/catalog/v1/lineage` returned HTTP 401 with the Flink API key and with the Kafka API key. A Schema Registry key was not minted. `gh workflow run` returned HTTP 403, so this runner could not repeat the read with a Cloud API key.

The console URL returns HTTP 200, `content-type: text/html`, title `Confluent Cloud`, and the body contains `login`.

https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage

There is no png, jpg, jpeg, webp, or gif in the git tree. The form should use the raw URL above.

## Capture checklist

The catalog route is still HTTP 404 for the keys this repo can use. A console capture drops in at `docs/evidence/lineage/stream-lineage.png`. After that file is on `main`, the form image link is:

https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/main/docs/evidence/lineage/stream-lineage.png

Until that file exists, the form link stays the declared export above. Do not submit the form.

1. Open https://confluent.cloud and sign in to the Confluent Cloud account for this project.
2. Open the environment `detroit-transit-mesh` (`env-n9y8kv`).
3. Open the cluster `detroit-transit-cluster` (`lkc-81owqp7`).
4. In the left menu, click **Stream Lineage**.
5. Alternate path. Open **Topics**, open `detroit.transit.enriched.vehicle_positions`, and click **Explore Stream Lineage** at the top right. On the embedded view, click **View full lineage**.
6. Direct URL after sign-in: https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage
7. The shot must show the cluster graph for `lkc-81owqp7`, including `detroit.transit.raw.vehicle_positions`, `detroit.transit.dim.gtfs_routes`, `detroit.transit.dim.gtfs_stops`, statement `detroit-transit-enrich-vehicle-positions`, topic `detroit.transit.enriched.vehicle_positions`, and the path through `detroit.transit.insight_input` and `detroit_transit_live_agent` into `detroit.transit.insights`.
8. On the lower right tool panel, click **Export**. Save the file as `docs/evidence/lineage/stream-lineage.png`.
9. Commit that file. The raw `main` URL above is then the form image.

The environment package read at 2026-12-13T15:03:17Z was `ADVANCED` (`reconcile` artifact on run 49125138662, `environment.json`). Advanced lineage can show a point in time. The terraform state artifact from 2026-12-13T14:25:08Z still records `stream_governance.package` as `ESSENTIALS`.
