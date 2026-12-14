# Stream Catalog lineage diagnosis

Captured `2026-12-13T15:07:51Z` from this environment, using the Kafka cluster admin key and the Flink developer key in terraform state. No secret values are in this file.

Stream Governance on `env-n9y8kv` is **ADVANCED**. The reconcile artifact from Actions run [49124681782](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49124681782) records `stream_governance_config.package = ADVANCED` and Schema Registry cluster `lsrc-yoxm98j` at `https://psrc-4m2v5xk.us-east-1.aws.confluent.cloud`, package ADVANCED. `main.tf` on this branch declares `package = "ADVANCED"`. An earlier sentence in this note said `main.tf` still said `ESSENTIALS`. That sentence was wrong for both the PR branch and `main`.

## Read on 2026-12-14

The terraform-state artifact `16698166947` (created `2026-12-13T21:32:37Z`) has output `schema_registry_api_key`. The note below that said state had no Schema Registry key was true of an older state and is not true of this artifact. No new key was minted for this read. The secret is not in this file.

| Call | HTTP |
| --- | --- |
| `GET /subjects` | 200, 9 subjects |
| `GET /catalog/v1/entity/type/kafka_topic/name/lsrc-yoxm98j:lkc-81owqp7:detroit.transit.enriched.vehicle_positions` | 200, `inputToProcesses` 0, `outputFromProcesses` 0 |
| same path for `detroit.transit.raw.vehicle_positions` | 200, both edge lists 0 |
| `GET /catalog/v1/lineage` on the Schema Registry host | 404 |
| `GET /catalog/v1/search/basic?types=kafka_topic&query=detroit.transit.enriched.vehicle_positions` | 200, one `kafka_topic` |

The supported read works. It does not show a raw-to-enriched edge. Maturity stays M2. The signed-in console page is still the human capture path: `https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage`. Counts are in `lineage-read-2026-12-14.json`.

## What returned 404

Catalog is not mounted on the Kafka REST host, the Flink REST host, or `api.confluent.cloud`.

| Credential | URL | HTTP |
| --- | --- | --- |
| Kafka cluster admin | `https://api.confluent.cloud/catalog/v1/search/basic?types=kafka_topic` | 404 `route_not_found` |
| Kafka cluster admin | `https://lkc-81owqp7.us-east-1.aws.public.confluent.cloud/catalog/v1/lineage` | 404 |
| Kafka cluster admin | `https://flink.us-east-1.aws.confluent.cloud/catalog/v1/lineage` | 404 |
| Flink developer | same three URLs | 404 |

`flink/agents/lineage.json` recorded this 404 for the Flink and Kafka keys. The path is not a catalog route on those hosts.

## What returned 401

The same keys against the Schema Registry host are the wrong scope. They are not Schema Registry keys. The state artifact used on 2026-12-13 had no Schema Registry API key. Artifact `16698166947` does.

| Credential | URL | HTTP |
| --- | --- | --- |
| Kafka cluster admin | `https://psrc-4m2v5xk.us-east-1.aws.confluent.cloud/subjects` | 401 |
| Kafka cluster admin | `.../catalog/v1/search/basic` | 401 |
| Kafka cluster admin | `.../catalog/v1/lineage` | 401 |
| Kafka cluster admin | `.../catalog/v1/entity/type/kafka_topic/name/...` | 401 |
| Flink developer | the same Schema Registry paths | 401 |

On the correct host, Kafka and Flink keys get HTTP 401. A Schema Registry key gets HTTP 404 from `/catalog/v1/lineage`. That path is not the documented read. The documented read is the entity API.

## Working read path

`GET {schema_registry}/catalog/v1/entity/type/kafka_topic/name/{qualifiedName}`

Qualified name shape from the Stream Catalog docs: `{lkc-id}:{topic}` and `{lsrc-id}:{lkc-id}:{topic}`.

`relationshipAttributes.inputToProcesses` and `relationshipAttributes.outputFromProcesses` are the lineage edges.

Auth is a Schema Registry API key. `scripts/ci/stream_catalog_lineage.py` can mint a short-lived key when the Cloud API secret is present. The 2026-12-14 read used the key already in terraform state and did not mint another. The entity returned HTTP 200. Both process edge lists were empty, so the read does not show raw to enriched. That empty result is why maturity stays M2. The missing piece is the edge, not the package and not the key.

Console path, signed-in only: `https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage`

That URL returns the Confluent login shell to an anonymous client. It is not a public lineage image.
