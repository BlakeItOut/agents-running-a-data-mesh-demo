# Create a data product container

Copy `products/_template` and fill it. The shape is [products/SPEC.md](products/SPEC.md). The module is `terraform/modules/data-product`. Do not add a new topic resource next to `terraform/topics.tf`.

The current gap table is [products/CONFORMANCE.md](products/CONFORMANCE.md). Regenerate it with the checker below. Do not edit that file by hand.

## Steps

1. Copy the stamp.

```bash
cp -a products/_template products/<product-key>
```

You should see `container.yaml`, `product.odps.yaml`, `contracts/`, `schemas/`, and `quality/assertions.yaml`.

2. Write the prompt into `description.purpose` on `product.odps.yaml`. Set `status` to `draft` until a read-back supports a higher maturity.

3. Fill the six ports. Input and output go on `inputPorts` and `outputPorts`. Control, observability, discovery, and management go on `managementPorts` with those `content` values. Give every output port a `contractId`.

4. Write one ODCS file per output port. The contract `id` equals that `contractId`. Put input contracts in the same `contracts/` directory when an input port names a `contractId`.

5. Add one JSON schema per owned topic under `schemas/`. Subject name is `<topic>-value`. In `container.yaml`, set `compatibility` to `BACKWARD` and `schemaValidation` to `true`.

6. Name Stream Catalog tags and business metadata. Tag and metadata names start with a letter and then use letters, digits, spaces, or `_`. Attributes include `owner` and `lifecycle`.

7. Write CEL assertions in `quality/assertions.yaml`. Leave `dataQuality.enableSchemaRules` false while `confluent.streamGovernancePackage` is `ESSENTIALS`. Schema rulesets need Advanced. The module turns on `confluent.value.schema.validation` for topics it creates.

8. Point `terraform.module` at `terraform/modules/data-product`. Leave `terraform.attached` false until a reviewed plan calls the module for topic names that no other resource already owns. The fixture call is `terraform/examples/data-product-container`. Do not apply the fixture.

9. Set `streamingAgent` and `lightning`. `enabled: false` and `used: false` are valid. Say why in `note`. If the agent is already deployed outside Terraform, set `terraformManaged` false so the module does not create a second Flink statement.

10. Record lineage. `lineage.verified` stays false until a Stream Catalog or CLI read-back is cited in `lineage.evidence`.

11. Set `owner.username` to the ODPS team member whose `role` is `owner`. Set `lifecycle.status` to the manifest `status`. Set `lifecycle.maturity` to the manifest `customProperties` value `maturity`.

12. Run the checks. Both commands should exit 0.

```bash
tools/verify/check_odps_odcs.sh
tools/verify/check_container.sh
```

`check_odps_odcs.sh` prints `PASS` for each manifest. `check_container.sh` prints `PASS: container structure` and a gap count. Then open `products/CONFORMANCE.md`.

13. Plan the module. From a shell that has Cloud API keys and the Schema Registry id:

```bash
terraform -chdir=terraform/examples/data-product-container init -backend=false
terraform -chdir=terraform/examples/data-product-container plan -refresh=false -input=false -no-color
```

A clean fixture plan lists creates for the sample topic, the JSON schema, subject compatibility `BACKWARD`, one tag, one tag binding, and business metadata. It lists no destroy. It lists no Flink statement and no Lightning Table while those inputs are empty. Update `products/evidence/module-plan.txt` when you re-plan. Do not apply the fixture.

## Conformance checklist

The checker scores these elements. `pass` means the files or the live flag support the element. `gap` means they do not.

| Element | Pass when |
| --- | --- |
| container | `container.yaml` validates and the bindings below resolve |
| odps_manifest | ODPS v1.1.0 file, same id as the container |
| odcs_output_ports | Every output port `contractId` matches an ODCS `id` |
| schema_registry | Every owned subject is marked `registered` and `schemaValidationLive` is true |
| terraform_module | `terraform.attached` is true for this product |
| catalog_tags | `catalog.registered` is true |
| business_metadata | `catalog.registered` is true |
| data_quality_rules | `dataQuality.live` is true |
| lifecycle | Manifest `status` matches the container |
| maturity | Manifest maturity matches. M2 and above need `maturityEvidenceLive` |
| owner | Username matches a team member with `role` `owner` |
| ports | All six ports are present |
| lineage | `lineage.verified` is true and the evidence file exists |
| streaming_agent | Disabled, or `terraformManaged` is true |
| lightning_tables | Unused, or `registered` is true |

Declaring a schema file is not the same as registering it. The Transit Live row keeps `schema_registry` at `gap` until a Schema Registry read-back sets `registered` and `schemaValidationLive`.
