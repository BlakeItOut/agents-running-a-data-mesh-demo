# Tableflow Iceberg resources for teardown

These resources are **not** in the destroy walk of terraform-state artifact `16697698816` (115 managed resources, serial 150, 2026-12-13T21:37:53Z). That walk is [destroy-plan.txt](destroy-plan.txt). Destroying that artifact does not delete this stack.

They live in a separate Terraform root, `terraform/tableflow-iceberg/`, with its own state artifact `terraform-state-tableflow`. The root is declared on PR #111. It is not on this branch. Nothing in this list has been applied.

The stack was moved out of `terraform/` after a reconcile plan of that root failed with `No valid credential sources found` for the AWS provider. Addresses have no `[0]` index.

## Customer AWS (us-east-1)

| Address | Name |
| --- | --- |
| `aws_s3_bucket.tableflow_iceberg` | `detroit-transit-tableflow-<aws account id>`, `force_destroy = true` |
| `aws_s3_bucket_public_access_block.tableflow_iceberg` | same bucket |
| `aws_s3_bucket_ownership_controls.tableflow_iceberg` | same bucket, `BucketOwnerEnforced` |
| `aws_s3_bucket_server_side_encryption_configuration.tableflow_iceberg` | SSE-S3 (`AES256`), not a customer KMS key |
| `aws_iam_role.tableflow_s3_access` | `detroit-transit-tableflow-s3-access` |
| `aws_iam_policy.tableflow_s3_access` | `detroit-transit-tableflow-s3` |
| `aws_iam_role_policy_attachment.tableflow_s3_access` | role + policy |
| `data.aws_caller_identity.current` | data source, not destroyed |

`prevent_destroy` is false.

The bucket and role are not removed by a destroy of the main Confluent state. Destroy this root with:

```bash
terraform -chdir=terraform/tableflow-iceberg destroy
```

That command needs `CONFLUENT_CLOUD_API_KEY`, `CONFLUENT_CLOUD_API_SECRET`, `AWS_ACCESS_KEY_ID`, and `AWS_SECRET_ACCESS_KEY` (optional `AWS_SESSION_TOKEN` for temporary keys), and the `terraform-state-tableflow` artifact. Log `terraform plan -destroy` in that directory before apply, the same gate as the main teardown. This change does not run that command.

`.github/workflows/terraform-teardown.yml` loads `terraform-state` only. It passes AWS keys into that job when they are set, and it refuses to plan the main root if that state contains a managed `aws_` resource and the keys are empty. It does not download `terraform-state-tableflow` and does not enter `terraform/tableflow-iceberg`.

S3 storage and request charges bill the AWS account. They are outside the $400 Confluent envelope.

## Confluent

| Address | What it is |
| --- | --- |
| `confluent_provider_integration.tableflow_iceberg` | display name `detroit-transit-tableflow-s3` |
| `confluent_service_account.tableflow_iceberg` | `detroit-transit-cluster-tableflow` |
| `confluent_role_binding.tableflow_iceberg_integration_owner` | `ResourceOwner` on that integration |
| `confluent_api_key.tableflow_iceberg` | Tableflow API key. The secret stays in this root's state. Do not print it. |
| `confluent_tableflow_topic.iceberg["detroit.transit.enriched.vehicle_positions"]` | Iceberg only, `byob_aws` |
| `confluent_tableflow_topic.iceberg["detroit.transit.insights"]` | Iceberg only, `byob_aws` |

Topics are only those two. No Delta format. No Confluent-managed storage.

Confluent list price from the Tableflow plan note: about **$0.10 per topic-hour** and **$0.04 per GB processed**. Two topics are about **$1.20** plus processed GB for a short window, under the $80 per-action cap. Not applied, so [COST_ACCOUNTING.md](COST_ACCOUNTING.md) does not add a ledger row.
