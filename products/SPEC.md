# Data product container

A data product container is the unit this mesh creates. One directory under `products/` holds the manifest, the contracts, the Schema Registry files, and the quality assertions. One call to `terraform/modules/data-product` registers the Confluent resources for topics that call creates. Filling that directory is how an agent adds a product. A new product does not add a one-off topic block beside `terraform/topics.tf`.

The manifest is an ODPS v1.1.0 document. The contracts are ODCS v3.2.0 documents. `container.yaml` is mesh metadata. It is not a Bitol file. `products/container.schema.json` is its schema. `tools/verify/check_container.py` reads it.

## Ports

Jean-Georges Perrin's container has six ports. ODPS v1.1.0 stores input and output on their own arrays. The other four use `managementPorts[].content`. This mesh uses these content strings.

| Port | Where it is written |
| --- | --- |
| input | `inputPorts` |
| output | `outputPorts`, each with `contractId` equal to an ODCS `id` |
| control | `managementPorts` content `control` |
| observability | `managementPorts` content `observability` |
| discovery | `managementPorts` content `discoverability` |
| management | `managementPorts` content `management` |

`control`, `observability`, and `discoverability` are examples in the ODPS v1.1.0 schema (`ManagementPort.content`, pin `04995037fc003ead1da27f65a40a09eb0664b591`). `management` is the fourth string this mesh requires. The schema does not close the enum. The container check does.

## What a complete container binds

| Element | Record |
| --- | --- |
| ODPS manifest | `product.odps.yaml`, `apiVersion` `v1.1.0` |
| ODCS contracts | One file per output port. `contractId` equals that file's `id`. |
| Schema Registry | One JSON schema per owned topic. Subject `<topic>-value`. Compatibility `BACKWARD`. Topic config `confluent.value.schema.validation` `true`. |
| Terraform | `terraform/modules/data-product`. Topics, schemas, subject config, catalog tags, business metadata. Flink statements when `flink` is set. Lightning Tables (`confluent_rtce_topic`) when `lightning_tables` is set. |
| Stream Catalog tags | At least one tag whose name is a letter followed by letters, digits, spaces, or `_`. |
| Business metadata | One definition bound to each owned topic. Attributes include `owner` and `lifecycle`. |
| Data quality rules | `quality/assertions.yaml`. CEL `CONDITION` rules on `WRITE`. |
| Lifecycle | ODPS `status`. One of `proposed`, `draft`, `active`, `deprecated`, `retired`. |
| Maturity | `customProperties` `maturity`, copied into `container.yaml`. |
| Owner | `team.members` entry with `role` `owner`, same `username` as `container.yaml`. |

Owned topics are the topics the product materializes. Inputs another product publishes are listed on input ports with `owned: false` and do not get a subject from this container.

## Maturity

| Level | Meaning |
| --- | --- |
| M0 | Proposed. No output port yet. |
| M1 | Manifest and contracts validate. The container does not claim cluster enforcement. |
| M2 | A read-back shows the owned topics in the cluster. Subject registration may still be open. |
| M3 | A read-back shows each owned subject registered, compatibility `BACKWARD`, and schema validation on. |
| M4 | `status` is `active`, and a lineage read-back is cited. |

M2 and above require `container.yaml` `maturityEvidenceLive: true` plus an evidence file. M1 requires a written note and does not require that flag.

## What this Confluent environment can register

The scaffold package is Stream Governance Essentials (`terraform/main.tf`, budget line A3). On that package the module can register topics, JSON schemas, subject compatibility, topic schema validation, Stream Catalog tags, business metadata, Flink statements, and Lightning Tables.

Schema Registry rulesets are documented by the provider as a Stream Governance Advanced feature. Advanced is not the scaffold package. The module rejects `enable_schema_rules` unless `stream_governance_package` is `ADVANCED`. Until then, `quality/assertions.yaml` is the assertion record, and broker-side schema validation is the runtime check the module turns on for topics it creates.

## Streaming Agent and Lightning Tables

Set `streamingAgent.enabled` when the product runs a Confluent Streaming Agent. The module stamps that agent only when `streamingAgent.terraformManaged` is true and `flink.statements` includes the SQL. A product that is already deployed by `scripts/ci/deploy_streaming_agent.py` leaves `terraformManaged` false so a second `confluent_flink_statement` is not introduced.

Set `lightning.used` only when this container creates the `confluent_rtce_topic`. An empty list is the record that this container does not create one.

## Addresses already in the live root

`terraform/topics.tf` and `terraform/insights_topic.tf` already own Detroit topic addresses. The module must not declare those names again. A second resource with the same name is a duplicate, and apply would fail or replace the topic. Move an address only in a reviewed plan that includes the `moved` block and the state artifact. The plan fixture `terraform/examples/data-product-container` uses the topic `mesh.container.plan.sample`, which is not a live topic.

## Checks

`tools/verify/check_odps_odcs.sh` validates every `*.odps.yaml` and `*.odcs.yaml` against the pinned Bitol schemas.

`tools/verify/check_container.sh` validates every `container.yaml`, checks the file bindings above, and writes `products/CONFORMANCE.md`. A gap in that table is a recorded result. A container that claims a live flag the files do not support is a failure.
