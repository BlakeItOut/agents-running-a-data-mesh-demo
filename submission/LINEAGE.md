# Stream Lineage evidence

The form link is the raw URL of [lineage-export.json](lineage-export.json).

https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/cursor/submission-final-assembly-form-ready-887a/submission/lineage-export.json

That file is the declared graph. Each node and edge names the file that declares it. Checked against `main` `232876096732890f1d2de1887e6d7d9e86b7caba`.

## Why this is the form link

`GET https://api.confluent.cloud/catalog/v1/lineage` returned HTTP 404 on 2026-12-13. The body is `route_not_found` / `Route not found`. The same status came back with the Flink API key and with no Authorization header. `GET https://api.confluent.cloud/catalog/v1/lineage/graph` returned the same 404. The response is in [evidence/catalog-lineage-404.json](evidence/catalog-lineage-404.json).

`GET https://psrc-4m2v5xk.us-east-1.aws.confluent.cloud/catalog/v1/lineage` returned HTTP 401 with the Flink API key and with the Kafka API key. A Schema Registry key was not minted. `gh workflow run` returned HTTP 403, so this runner could not repeat the read with a Cloud API key.

The console URL returns HTTP 200, `content-type: text/html`, title `Confluent Cloud`, and the body contains `login`.

https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage

There is no png, jpg, jpeg, webp, or gif in the git tree. The form should use the raw URL above.

## Capture checklist

Use this only if you are signed in and can replace the form link with a public image.

1. Open https://confluent.cloud and sign in to the Confluent Cloud account for this project.
2. Open the environment `detroit-transit-mesh` (`env-n9y8kv`).
3. Open the cluster `detroit-transit-cluster` (`lkc-81owqp7`).
4. In the left menu, click **Stream Lineage**.
5. Alternate path. Open **Topics**, open `detroit.transit.enriched.vehicle_positions`, and click **Explore Stream Lineage** at the top right. On the embedded view, click **View full lineage**.
6. Direct URL after sign-in: https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage
7. On the lower right tool panel, click **Export** and save the diagram.
8. Host the image at a public URL. Replace the form link with that URL.

The environment package read at 2026-12-13T15:03:17Z was `ADVANCED` (`reconcile` artifact on run 49125138662, `environment.json`). Advanced lineage can show a point in time. The terraform state artifact from 2026-12-13T14:25:08Z still records `stream_governance.package` as `ESSENTIALS`.
