# Data Products (ODPS / ODCS)

This directory is the **lingua franca** for data products in the prompt-to-data-product streaming application. Infrastructure (Confluent Cloud, topics, RBAC) lives in `terraform/`; here we describe **what a data product is**, independent of how it is hosted.

We follow the Linux Foundation [Bitol](https://bitol.io/) project standards chaired by Jean-Georges Perrin (JGP), author of *Building Data Products* (O'Reilly) and *Implementing Data Mesh*:

| Standard | Role | Version used here |
| --- | --- | --- |
| **[ODPS](https://bitol.io/odps/)** — Open Data Product Standard | YAML manifest for a data product: identity, lifecycle, ports, team, SBOM, AI context | **v1.1.0** |
| **[ODCS](https://bitol.io/odcs/)** — Open Data Contract Standard | Contract for a dataset behind a port: schema, quality, SLA, ownership, servers | **v3.x** (templates target **v3.2.0**) |

Official docs and schemas: [ODPS](https://bitol-io.github.io/open-data-product-standard/v1.1.0/), [ODCS](https://bitol-io.github.io/open-data-contract-standard/v3.2.0/).

## How this project uses the standards

```
User prompt
    │
    ▼
ODPS manifest  ◄── shared language for user, agents, and platform
    │
    ├── inputPorts[]  ──contractId──►  ODCS contracts (source feeds / streams)
    └── outputPorts[] ──contractId──►  ODCS contracts (published event streams)
              │
              ▼
   Confluent Streaming Agent + Flink
   materialize topics, schemas, and transforms
```

1. **Prompt → ODPS** — A natural-language request (e.g. “Detroit transit vehicle positions”) is compiled into an ODPS v1.1.0 manifest under `data-products/`.
2. **Ports → ODCS** — Each `inputPort` and `outputPort` binds an ODCS contract via `contractId`. The contract is the enforceable agreement for schema, quality, and SLA of that stream.
3. **Agents + Flink materialize** — A Confluent Streaming Agent (with Flink SQL / streaming jobs) turns the manifest into Kafka topics, Schema Registry subjects, and enrichment pipelines. Terraform remains the infra plan; ODPS/ODCS describe the *product*.
4. **Manifest as shared language** — Requesting users, coding/ops agents, and the Confluent platform all read the same YAML. Governance and discoverability hang off the product id, domain, status, and management ports—not off ad-hoc topic names.

## Lifecycle framing (Perrin / Bitol)

Perrin’s data product model (see *Building Data Products* and [bitol.io](https://bitol.io/)) treats a product as a managed asset with clear ownership and interfaces. We map that framing onto ODPS/ODCS as follows:

| Concern | Where it lives |
| --- | --- |
| **Ownership** | ODPS `team` / `support`; ODCS `team` and roles on the bound contracts |
| **Ports** | ODPS `inputPorts` (expectations) and `outputPorts` (promises); each port’s `contractId` → ODCS |
| **Governance** | ODPS `status` lifecycle (`proposed` → `draft` → `active` → `deprecated` → `retired`), tags, authoritative definitions; ODCS quality + `slaProperties` |
| **Discoverability** | ODPS fundamentals (`id`, `name`, `domain`, `type`), `managementPorts` (catalog / observability), and (v1.1.0) `context` for AI agents |

Streaming products in this repo typically use `outputPorts[].type: eventStream` and ODCS schema objects with `physicalType: topic` on Kafka servers.

## Layout

```
data-products/
├── README.md                          ← this file
├── templates/
│   ├── data-product.odps.yaml         ← annotated ODPS v1.1.0 template
│   └── data-contract.odcs.yaml        ← annotated ODCS v3.x template (streaming output)
└── examples/
    ├── detroit-transit-vehicle-positions.odps.yaml
    └── vehicle-positions-enriched.odcs.yaml   ← output port contractId 3a9f1c22-8d4e-4b7a-9c01-5e6f7a8b9c0d
```

Start from the templates when compiling a new product; use the Detroit example as a worked streaming reference. Its output port `vehicle-positions-enriched` binds `examples/vehicle-positions-enriched.odcs.yaml`. Input-port `contractId`s are declared on the manifest; companion source contracts are a later unit (real DDOT/SMART endpoints).

## Validation

ODPS and ODCS manifests are YAML documents that are **machine-checkable against the official Bitol JSON Schemas**. That validation is our contract for what “data product” means in this project—complementing `terraform plan` for infrastructure.

| Artifact | Schema |
| --- | --- |
| `*.odps.yaml` | [ODPS JSON Schema](https://github.com/bitol-io/open-data-product-standard/tree/main/schema) (also on [SchemaStore](https://www.schemastore.org/) for `*.odps.yaml`) |
| `*.odcs.yaml` | [ODCS JSON Schema](https://github.com/bitol-io/open-data-contract-standard/tree/main/schema) |

Example local checks (install a JSON Schema validator of your choice):

```bash
# ODPS
check-jsonschema --schemauri \
  https://raw.githubusercontent.com/bitol-io/open-data-product-standard/main/schema/odps-json-schema-v1.1.0.json \
  data-products/examples/detroit-transit-vehicle-positions.odps.yaml

# ODCS
check-jsonschema --schemauri \
  https://raw.githubusercontent.com/bitol-io/open-data-contract-standard/main/schema/odcs-json-schema-v3.2.0.json \
  data-products/templates/data-contract.odcs.yaml
```

Editors that consume SchemaStore will lint `*.odps.yaml` / ODCS files without extra setup.

## References

- [Bitol](https://bitol.io/) — Linux Foundation AI & Data project
- [Open Data Product Standard (ODPS) v1.1.0](https://bitol-io.github.io/open-data-product-standard/v1.1.0/)
- [Open Data Contract Standard (ODCS) v3.2.0](https://bitol-io.github.io/open-data-contract-standard/v3.2.0/)
- Perrin, Jean-Georges. *Building Data Products*. O'Reilly.
- Perrin, Jean-Georges. *Implementing Data Mesh*.
