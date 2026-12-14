# Tableflow Iceberg resources for teardown

These addresses are **not** in the destroy walk of terraform-state artifact `16697698816` (115 managed resources, serial 150, 2026-12-13T21:37:53Z). That walk is [destroy-plan.txt](destroy-plan.txt). Destroying only that set, once these resources exist, leaves the S3 bucket and the IAM role.

Nothing in this list has been applied. The declaration is `terraform/tableflow_iceberg.tf` on PR #111 (`enable_tableflow_iceberg` defaults to true). It is not on this branch. Addresses below are what that file creates. `count` and `for_each` produce the `[0]` and `["topic"]` indexes.

## Customer AWS (us-east-1)

| Address | Name |
| --- | --- |
| `aws_s3_bucket.tableflow_iceberg[0]` | `detroit-transit-tableflow-<aws account id>` |
| `aws_s3_bucket_public_access_block.tableflow_iceberg[0]` | same bucket |
| `aws_s3_bucket_ownership_controls.tableflow_iceberg[0]` | same bucket, `BucketOwnerEnforced` |
| `aws_s3_bucket_server_side_encryption_configuration.tableflow_iceberg[0]` | SSE-S3 (`AES256`), not a customer KMS key |
| `aws_iam_role.tableflow_s3_access[0]` | `detroit-transit-tableflow-s3-access` |
| `aws_iam_policy.tableflow_s3_access[0]` | `detroit-transit-tableflow-s3` |
| `aws_iam_role_policy_attachment.tableflow_s3_access[0]` | role + policy |
| `data.aws_caller_identity.current[0]` | data source, not destroyed |

`force_destroy` is true on the bucket. `prevent_destroy` is false.

The bucket and role are not removed by a Confluent-only destroy. `.github/workflows/terraform-teardown.yml` reads `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (and optional `AWS_SESSION_TOKEN`) from Actions secrets of those names. If the restored state contains any managed `aws_` resource and those two keys are empty, the workflow exits before `terraform plan -destroy`. Serial 150 has no `aws_` resources, so a plan of that state still runs with Confluent credentials only.

S3 storage and request charges bill the AWS account. They are outside the $400 Confluent envelope.

## Confluent

| Address | What it is |
| --- | --- |
| `confluent_provider_integration.tableflow_iceberg[0]` | display name `detroit-transit-tableflow-s3` |
| `confluent_service_account.tableflow_iceberg[0]` | `detroit-transit-cluster-tableflow` |
| `confluent_role_binding.tableflow_iceberg_integration_owner[0]` | `ResourceOwner` on that integration |
| `confluent_api_key.tableflow_iceberg[0]` | Tableflow API key. The secret stays in Terraform state. Do not print it. |
| `confluent_tableflow_topic.iceberg["detroit.transit.enriched.vehicle_positions"]` | Iceberg only, `byob_aws` |
| `confluent_tableflow_topic.iceberg["detroit.transit.insights"]` | Iceberg only, `byob_aws` |

Topics are only those two. No Delta format. No Confluent-managed storage.

Confluent list price from the Tableflow plan note: about **$0.10 per topic-hour** and **$0.04 per GB processed**. Two topics are about **$1.20** plus processed GB for a short window, under the $80 per-action cap. Not applied, so [COST_ACCOUNTING.md](COST_ACCOUNTING.md) does not add a ledger row.

## How destroy reaches them

After an apply puts these resources in the `terraform-state` artifact, teardown has to run from a commit that contains the AWS provider in `terraform/` (PR #111) and has both Confluent and AWS credentials. `terraform plan -destroy` then includes these addresses. Until that apply, they are not part of the 115-resource set.
