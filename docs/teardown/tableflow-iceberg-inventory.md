# Tableflow Iceberg resources for teardown

These resources are **not** in the destroy walk of terraform-state artifact `16697698816` (115 managed resources, serial 150, 2026-12-13T21:37:53Z). That walk is staged on PR #110. Destroying only that set leaves the bucket, the IAM role, and the Tableflow topics.

Nothing in this list has been applied. Addresses below are what `terraform/tableflow_iceberg.tf` will create when `enable_tableflow_iceberg` is true (the default).

Plan attempt on 2026-12-14, this environment, Terraform 1.9.8:

- `terraform validate` succeeded, including with `TF_VAR_enable_tableflow_iceberg=false`.
- `terraform plan` exited 1 before any provider call: `confluent_cloud_api_key` and `confluent_cloud_api_secret` are unset and have no default.
- `scripts/plan-tableflow-iceberg.sh` exited 2. Missing `CONFLUENT_CLOUD_API_KEY` / `CONFLUENT_CLOUD_API_SECRET` and `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`.
- `gh secret list` returned HTTP 403, so this run cannot see whether those Actions secrets exist.
- terraform-state artifact `16698166947` (serial 150, the same walk as PR #110) contains no `aws_*` resources and no Cloud API key. The cluster admin, Flink, and Schema Registry keys in that state are not Cloud API keys.
- A Lightning `SELECT` against `detroit.transit.enriched.vehicle_positions` with each of those three keys returned HTTP 401. The query needs the Cloud API key.
- Schema Registry `GET` of `detroit.transit.enriched.vehicle_positions-value` with the schema-registry key in that state returned the subject (22 fields). That is the subject the spot check conforms against. It is not a row query.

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

`force_destroy` is true on the bucket so `terraform destroy` can delete Iceberg objects. `prevent_destroy` is false.

The bucket and role are **not** removed by a Confluent-only destroy. The teardown workflow must have `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (GitHub Actions secrets, same names) or these two remain after the Confluent environment is gone. Optional `AWS_SESSION_TOKEN` when the keys are temporary.

S3 storage and request charges bill the AWS account. They are outside the $400 Confluent envelope.

## Confluent

| Address | What it is |
| --- | --- |
| `confluent_provider_integration.tableflow_iceberg[0]` | display name `detroit-transit-tableflow-s3`, trusts the IAM role above |
| `confluent_service_account.tableflow_iceberg[0]` | `detroit-transit-cluster-tableflow` |
| `confluent_role_binding.tableflow_iceberg_integration_owner[0]` | `ResourceOwner` on that integration |
| `confluent_api_key.tableflow_iceberg[0]` | Tableflow API key. The secret is in Terraform state. Do not print it. |
| `confluent_tableflow_topic.iceberg["detroit.transit.enriched.vehicle_positions"]` | Iceberg only, `byob_aws` |
| `confluent_tableflow_topic.iceberg["detroit.transit.insights"]` | Iceberg only, `byob_aws` |

Topics are only those two. No Delta format. No Confluent-managed storage.

Confluent list price used for the plan note: about **$0.10 per topic-hour** and **$0.04 per GB processed**. Two topics through the submission window are about **$1.20** plus a few cents of GB, under the $80 per-action cap. Not applied, so no ledger row.

## How to destroy

After the resources are in the `terraform-state` artifact, `terraform destroy` on `terraform/` with both Confluent and AWS credentials removes them. Until AWS credentials are on the teardown workflow, destroy of this set cannot succeed. Workflow: `.github/workflows/tableflow-iceberg.yml` (plan or apply) and `.github/workflows/terraform-teardown.yml` (does not yet pass AWS credentials; that gap is the strand risk).
