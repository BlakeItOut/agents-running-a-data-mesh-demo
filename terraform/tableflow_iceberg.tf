# Tableflow → Apache Iceberg for exactly two topics:
#   detroit.transit.enriched.vehicle_positions
#   detroit.transit.insights
#
# Storage is a customer-owned S3 bucket in AWS us-east-1 (same region as the
# Kafka cluster). Confluent assumes an IAM role in this account via a provider
# integration. There is no Confluent-managed storage.
#
# Spend (list price, not a Costs API actual): Tableflow bills per topic-hour
# and per GB processed. At $0.10 per topic-hour, two topics for the hours left
# before the deadline are about $1.20, plus $0.04/GB. That is inside the $400
# envelope and under the $80 per-action cap. BYOB storage is not Confluent
# Managed Storage. S3 request and storage charges land on the AWS account,
# outside the Confluent credit. Do not apply until `terraform plan` is logged.
#
# Credentials this plan needs, and where they are supplied:
#   CONFLUENT_CLOUD_API_KEY / CONFLUENT_CLOUD_API_SECRET
#     GitHub Actions secrets, and TF_VAR_confluent_cloud_api_key / _secret
#   AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY
#     GitHub Actions secrets of the same names, for an IAM principal that can
#     create an S3 bucket and an IAM role in us-east-1. Optional AWS_SESSION_TOKEN
#     when the principal is temporary. The aws provider reads these env vars.
#     They are not in this repo. Do not invent a bucket name's account id,
#     a role ARN, or a placeholder key.
#
# Plan (after the terraform-state artifact is restored so existing resources
# are not recreated), then apply only that saved plan:
#   export TF_VAR_confluent_cloud_api_key="$CONFLUENT_CLOUD_API_KEY"
#   export TF_VAR_confluent_cloud_api_secret="$CONFLUENT_CLOUD_API_SECRET"
#   bash scripts/plan-tableflow-iceberg.sh
# Dispatch: .github/workflows/tableflow-iceberg.yml (workflow_dispatch only).
#
# Teardown: prevent_destroy is false and the bucket has force_destroy so a
# later destroy can remove Iceberg objects. Register the addresses in
# docs/teardown/tableflow-iceberg-inventory.md. The 115-resource destroy walk
# does not include them. Destroy also needs the AWS keys or the bucket and
# role remain after Confluent is gone.

locals {
  tableflow_iceberg_topics = toset([
    "detroit.transit.enriched.vehicle_positions",
    "detroit.transit.insights",
  ])
  tableflow_customer_role_name = "detroit-transit-tableflow-s3-access"
  tableflow_account_id         = try(data.aws_caller_identity.current[0].account_id, "")
  tableflow_customer_role_arn  = "arn:aws:iam::${local.tableflow_account_id}:role/${local.tableflow_customer_role_name}"
}

data "aws_caller_identity" "current" {
  count = var.enable_tableflow_iceberg ? 1 : 0
}

resource "aws_s3_bucket" "tableflow_iceberg" {
  count         = var.enable_tableflow_iceberg ? 1 : 0
  bucket        = "${var.tableflow_s3_bucket_prefix}-${data.aws_caller_identity.current[count.index].account_id}"
  force_destroy = true

  lifecycle {
    prevent_destroy = false
    precondition {
      condition     = var.cloud_provider == "AWS" && var.region == "us-east-1"
      error_message = "Tableflow Iceberg storage must be an S3 bucket in AWS us-east-1, the Kafka cluster region."
    }
  }
}

resource "aws_s3_bucket_public_access_block" "tableflow_iceberg" {
  count                   = var.enable_tableflow_iceberg ? 1 : 0
  bucket                  = aws_s3_bucket.tableflow_iceberg[count.index].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "tableflow_iceberg" {
  count  = var.enable_tableflow_iceberg ? 1 : 0
  bucket = aws_s3_bucket.tableflow_iceberg[count.index].id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "tableflow_iceberg" {
  count  = var.enable_tableflow_iceberg ? 1 : 0
  bucket = aws_s3_bucket.tableflow_iceberg[count.index].id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# The provider integration is created with the role ARN before the role exists.
# Confluent returns its own IAM role and an external id; the role trust policy
# below uses those. This is the provider's documented break of the cycle.
resource "confluent_provider_integration" "tableflow_iceberg" {
  count        = var.enable_tableflow_iceberg ? 1 : 0
  display_name = "detroit-transit-tableflow-s3"

  environment {
    id = confluent_environment.detroit_transit.id
  }

  aws {
    customer_role_arn = local.tableflow_customer_role_arn
  }

  lifecycle {
    prevent_destroy = false
  }
}

resource "aws_iam_role" "tableflow_s3_access" {
  count       = var.enable_tableflow_iceberg ? 1 : 0
  name        = local.tableflow_customer_role_name
  description = "Assumed by Confluent Tableflow to write Detroit Iceberg tables"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          AWS = confluent_provider_integration.tableflow_iceberg[count.index].aws[0].iam_role_arn
        }
        Action = "sts:AssumeRole"
        Condition = {
          StringEquals = {
            "sts:ExternalId" = confluent_provider_integration.tableflow_iceberg[count.index].aws[0].external_id
          }
        }
      },
      {
        Effect = "Allow"
        Principal = {
          AWS = confluent_provider_integration.tableflow_iceberg[count.index].aws[0].iam_role_arn
        }
        Action = "sts:TagSession"
      }
    ]
  })
}

resource "aws_iam_policy" "tableflow_s3_access" {
  count       = var.enable_tableflow_iceberg ? 1 : 0
  name        = "detroit-transit-tableflow-s3"
  description = "Tableflow Iceberg access to the Detroit transit bucket. Includes DeleteObject so compaction can remove files."

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetBucketLocation",
          "s3:ListBucketMultipartUploads",
          "s3:ListBucket",
        ]
        Resource = aws_s3_bucket.tableflow_iceberg[count.index].arn
      },
      {
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:PutObjectTagging",
          "s3:GetObject",
          "s3:DeleteObject",
          "s3:AbortMultipartUpload",
          "s3:ListMultipartUploadParts",
        ]
        Resource = "${aws_s3_bucket.tableflow_iceberg[count.index].arn}/*"
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "tableflow_s3_access" {
  count      = var.enable_tableflow_iceberg ? 1 : 0
  role       = aws_iam_role.tableflow_s3_access[count.index].name
  policy_arn = aws_iam_policy.tableflow_s3_access[count.index].arn
}

resource "confluent_service_account" "tableflow_iceberg" {
  count        = var.enable_tableflow_iceberg ? 1 : 0
  display_name = "${var.cluster_name}-tableflow"
  description  = "Owns the Tableflow API key for Detroit Iceberg materialization"
}

resource "confluent_role_binding" "tableflow_iceberg_integration_owner" {
  count       = var.enable_tableflow_iceberg ? 1 : 0
  principal   = "User:${confluent_service_account.tableflow_iceberg[count.index].id}"
  role_name   = "ResourceOwner"
  crn_pattern = "${confluent_environment.detroit_transit.resource_name}/provider-integration=${confluent_provider_integration.tableflow_iceberg[count.index].id}"
}

resource "confluent_api_key" "tableflow_iceberg" {
  count        = var.enable_tableflow_iceberg ? 1 : 0
  display_name = "${var.cluster_name}-tableflow-api-key"
  description  = "Tableflow API key for Detroit Iceberg topics"

  owner {
    id          = confluent_service_account.tableflow_iceberg[count.index].id
    api_version = confluent_service_account.tableflow_iceberg[count.index].api_version
    kind        = confluent_service_account.tableflow_iceberg[count.index].kind
  }

  managed_resource {
    id          = "tableflow"
    api_version = "tableflow/v1"
    kind        = "Tableflow"

    environment {
      id = confluent_environment.detroit_transit.id
    }
  }

  depends_on = [
    confluent_role_binding.tableflow_iceberg_integration_owner,
  ]

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_tableflow_topic" "iceberg" {
  for_each      = var.enable_tableflow_iceberg ? local.tableflow_iceberg_topics : toset([])
  display_name  = each.key
  table_formats = ["ICEBERG"]

  environment {
    id = confluent_environment.detroit_transit.id
  }

  kafka_cluster {
    id = confluent_kafka_cluster.detroit_transit.id
  }

  byob_aws {
    bucket_name             = aws_s3_bucket.tableflow_iceberg[0].bucket
    provider_integration_id = confluent_provider_integration.tableflow_iceberg[0].id
  }

  credentials {
    key    = confluent_api_key.tableflow_iceberg[0].id
    secret = confluent_api_key.tableflow_iceberg[0].secret
  }

  # Topics and their Schema Registry subjects already exist. Do not depend on
  # confluent_kafka_topic.detroit_transit_agent: that resource is not in the
  # current state, and a targeted plan would try to create the insights topic
  # again. error_handling stays at the provider default (SUSPEND).

  depends_on = [
    aws_iam_role_policy_attachment.tableflow_s3_access,
    aws_s3_bucket_public_access_block.tableflow_iceberg,
    aws_s3_bucket_server_side_encryption_configuration.tableflow_iceberg,
  ]

  lifecycle {
    prevent_destroy = false
  }
}
