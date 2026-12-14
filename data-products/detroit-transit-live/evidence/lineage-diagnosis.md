# Stream Catalog lineage diagnosis

Captured `2026-12-13T15:07:51Z` from this environment, using the Kafka cluster admin key and the Flink developer key in terraform state. No secret values are in this file.

Stream Governance on `env-n9y8kv` is **ADVANCED**. The reconcile artifact from Actions run [49124681782](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49124681782) records `stream_governance_config.package = ADVANCED` and Schema Registry cluster `lsrc-yoxm98j` at `https://psrc-4m2v5xk.us-east-1.aws.confluent.cloud`, package ADVANCED. Terraform in `main.tf` still says `ESSENTIALS`. That file was not applied here, because an apply would try to downgrade the live package.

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

The same keys against the Schema Registry host are the wrong scope. They are not Schema Registry keys. Terraform state has no Schema Registry API key.

| Credential | URL | HTTP |
| --- | --- | --- |
| Kafka cluster admin | `https://psrc-4m2v5xk.us-east-1.aws.confluent.cloud/subjects` | 401 |
| Kafka cluster admin | `.../catalog/v1/search/basic` | 401 |
| Kafka cluster admin | `.../catalog/v1/lineage` | 401 |
| Kafka cluster admin | `.../catalog/v1/entity/type/kafka_topic/name/...` | 401 |
| Flink developer | the same Schema Registry paths | 401 |

On the correct host, `/catalog/v1/lineage` is not a 404. It is 401 until the key is a Schema Registry key. That path is still not the documented read. The documented read is the entity API.

## Working read path

`GET {schema_registry}/catalog/v1/entity/type/kafka_topic/name/{qualifiedName}`

Qualified name shape from the Stream Catalog docs: `{lkc-id}:{topic}` and `{lsrc-id}:{lkc-id}:{topic}`.

`relationshipAttributes.inputToProcesses` and `relationshipAttributes.outputFromProcesses` are the lineage edges.

Auth is a Schema Registry API key, or a Cloud API key that can mint one. `scripts/ci/stream_catalog_lineage.py` mints a short-lived key for service account `sa-9w29p0y` (EnvironmentAdmin), reads the entity, and deletes the key. Dispatch of that read from this run failed: `gh workflow run flink-statements.yml` returned HTTP 403 `Resource not accessible by integration`. The Cloud API secret is not in this environment, and terraform state has no Schema Registry key to substitute.

Missing scope: a Schema Registry API key for `lsrc-yoxm98j` (or a Cloud API key that can mint one). `CloudClusterAdmin` on `lkc-81owqp7` and `FlinkDeveloper` are not that scope. ADVANCED is already on the environment, so the package is not the gap.

Console path, signed-in only: `https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage`

That URL returns the Confluent login shell to an anonymous client. It is not a public lineage image.
