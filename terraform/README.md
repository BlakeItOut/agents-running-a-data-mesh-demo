# Detroit transit Terraform scaffold

Declares the Confluent Cloud footprint for this contest track:

| Resource | Default name |
| --- | --- |
| Environment (Stream Governance ADVANCED) | `detroit-transit-mesh` |
| Schema Registry cluster (data source; provider 2.x has no cluster resource) | `lsrc-yoxm98j` in `us-east-1`, package `ADVANCED` |
| Kafka cluster (Standard, SINGLE_ZONE) | `detroit-transit-cluster` |
| Flink compute pool (`max_cfu = 5`) | `detroit-transit-flink-pool` |
| Topics | `detroit.transit.raw.vehicle_positions`, `detroit.transit.enriched.vehicle_positions`, `detroit.transit.service_alerts`, `detroit.transit.data_products`, `detroit.transit.ops.events`, `detroit.transit.dim.gtfs_routes`, `detroit.transit.dim.gtfs_stops` |
| Flink statements (optional, default on) | Dim/stream DDL + continuous `detroit-transit-enrich-vehicle-positions` |
| Lightning Table (RTCE) | `detroit.transit.enriched.vehicle_positions` |

Region default: **AWS `us-east-1`**. Credentials: organization-level **Cloud API Keys** via `CONFLUENT_CLOUD_API_KEY` / `CONFLUENT_CLOUD_API_SECRET` (or `TF_VAR_*`). Never commit secrets or `*.tfstate`.

## Local-state limitation (GitHub Actions contest build)

This scaffold **does not configure a remote Terraform backend**. For Streamhouse Builders Day 2026 CI:

- Plan / apply / destroy run from [`.github/workflows/terraform.yml`](../.github/workflows/terraform.yml) and [`.github/workflows/terraform-teardown.yml`](../.github/workflows/terraform-teardown.yml).
- State lives in the workflow artifact named **`terraform-state`**.
- Every plan, apply, and destroy **downloads that artifact when present** before `terraform init`, then re-uploads state afterward.
- There is **no** extra cloud account or paid state service for this contest path.

Prefer a remote backend later if this project outlives the contest; do not add one that requires new paid infra for the weekend build.

## CI usage (first plan)

1. Confirm repo secrets `CONFLUENT_CLOUD_API_KEY` and `CONFLUENT_CLOUD_API_SECRET` exist.
2. Actions → **terraform** → Run workflow → **mode = plan** → Run workflow  
   or: `gh workflow run terraform.yml -f mode=plan`
3. Review the workflow **Summary** (creates/changes/destroys + estimated resources) and the `terraform-plan-*` artifact. This logged plan is required by [BUDGET.md](../BUDGET.md) before apply.
4. When ready: Run workflow again with **mode = apply** (or `gh workflow run terraform.yml -f mode=apply`). The apply job summary records non-secret resource IDs.
5. After the form is filed, Atlas triggers **terraform-teardown** with `confirm=DESTROY`, `atlas=ATLAS`, and `submission_filed=FILED`. That workflow logs `terraform plan -destroy` and uploads it before applying the saved plan. A dispatch with empty inputs logs the plan and does not delete. See [docs/teardown/README.md](../docs/teardown/README.md).

## Schema governance apply

`terraform/schemas.tf` registers subjects from `schemas/registry/topics.json`. A full apply also wants to create `detroit.transit.insight_input` and `detroit.transit.insights`, which already exist and are not in state. Use a targeted plan so that drift is not applied:

```bash
gh workflow run terraform.yml --ref <this-branch> -f mode=plan \
  -f targets="confluent_service_account.schema_governance confluent_role_binding.schema_governance_environment_admin confluent_role_binding.schema_governance_data_steward confluent_api_key.schema_registry confluent_schema.governed confluent_subject_config.governed confluent_tag.mesh confluent_tag_binding.topic confluent_tag_binding.schema confluent_business_metadata.data_product confluent_business_metadata_binding.topic"
```

Review the workflow summary. It must be creates of those addresses only, with no destroys. Then run the same command with `-f mode=apply`.

Schema registration is budget line A3. The environment package in `main.tf` is ADVANCED because that is the live package and Confluent cannot downgrade it.

Broker schema validation is not part of this apply. Cluster `lkc-81owqp7` is Standard. `confluent.value.schema.validation` does not stick.

## Local commands

```bash
export CONFLUENT_CLOUD_API_KEY=...
export CONFLUENT_CLOUD_API_SECRET=...
export TF_VAR_confluent_cloud_api_key="$CONFLUENT_CLOUD_API_KEY"
export TF_VAR_confluent_cloud_api_secret="$CONFLUENT_CLOUD_API_SECRET"

terraform init
terraform validate
terraform plan -out=tfplan
# terraform apply tfplan   # only after reviewing the plan
```

See also: [docs/setup/TERRAFORM_GUIDE.md](../docs/setup/TERRAFORM_GUIDE.md), [VERIFICATION.md](../VERIFICATION.md), `.cursor/skills/confluent-terraform`.
