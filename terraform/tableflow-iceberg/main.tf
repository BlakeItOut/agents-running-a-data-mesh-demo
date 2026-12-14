# Tableflow → Apache Iceberg for exactly two topics:
#   detroit.transit.enriched.vehicle_positions
#   detroit.transit.insights
#
# This is its own Terraform root. The Confluent reconcile plan runs in
# terraform/ and must not need a customer AWS account. State for this root
# is the artifact terraform-state-tableflow, not terraform-state.
# Destroying the main root does not delete this bucket or role.
#
# Storage is a customer-owned S3 bucket in AWS us-east-1. Confluent assumes
# an IAM role in that account. There is no Confluent-managed storage.
#
# Spend (list price): about $0.10 per topic-hour. Two topics through the
# deadline are about $1.20, plus $0.04/GB processed. Under the $80 cap.
# S3 charges land on the AWS account, outside the $400 Confluent envelope.
#
# Credentials, and where they are supplied:
#   CONFLUENT_CLOUD_API_KEY / CONFLUENT_CLOUD_API_SECRET
#     GitHub Actions secrets, and TF_VAR_confluent_cloud_api_key / _secret.
#     Cloud API keys, not cluster keys.
#   AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY
#     GitHub Actions secrets of the same names. The principal must be able
#     to create this bucket and IAM role in us-east-1. Optional
#     AWS_SESSION_TOKEN when the keys are temporary.
# Do not invent a bucket, account id, or role ARN.
#
#   bash scripts/plan-tableflow-iceberg.sh
# Dispatch: .github/workflows/tableflow-iceberg.yml (workflow_dispatch only).

terraform {
  required_version = ">= 1.0"

  required_providers {
    confluent = {
      source  = "confluentinc/confluent"
      version = "~> 2.0"
    }
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.17.0, < 6.0.0"
    }
  }
}

provider "confluent" {
  cloud_api_key    = var.confluent_cloud_api_key
  cloud_api_secret = var.confluent_cloud_api_secret
}

provider "aws" {
  region = "us-east-1"
}

variable "confluent_cloud_api_key" {
  type      = string
  sensitive = true
}

variable "confluent_cloud_api_secret" {
  type      = string
  sensitive = true
}

variable "tableflow_s3_bucket_prefix" {
  type    = string
  default = "detroit-transit-tableflow"
}

locals {
  tableflow_iceberg_topics = toset([
    "detroit.transit.enriched.vehicle_positions",
    "detroit.transit.insights",
  ])
  tableflow_customer_role_name = "detroit-transit-tableflow-s3-access"
  tableflow_customer_role_arn  = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/${local.tableflow_customer_role_name}"
}

data "confluent_environment" "detroit" {
  display_name = "detroit-transit-mesh"
}

data "confluent_kafka_cluster" "detroit" {
  display_name = "detroit-transit-cluster"
  environment {
    id = data.confluent_environment.detroit.id
  }
}

data "aws_caller_identity" "current" {}

resource "aws_s3_bucket" "tableflow_iceberg" {
  bucket        = "${var.tableflow_s3_bucket_prefix}-${data.aws_caller_identity.current.account_id}"
  force_destroy = true

  lifecycle {
    prevent_destroy = false
  }
}

resource "aws_s3_bucket_public_access_block" "tableflow_iceberg" {
  bucket                  = aws_s3_bucket.tableflow_iceberg.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "tableflow_iceberg" {
  bucket = aws_s3_bucket.tableflow_iceberg.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "tableflow_iceberg" {
  bucket = aws_s3_bucket.tableflow_iceberg.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# The integration is created with the role ARN before the role exists.
# Confluent returns its IAM role and an external id. The trust policy uses those.
resource "confluent_provider_integration" "tableflow_iceberg" {
  display_name = "detroit-transit-tableflow-s3"

  environment {
    id = data.confluent_environment.detroit.id
  }

  aws {
    customer_role_arn = local.tableflow_customer_role_arn
  }

  lifecycle {
    prevent_destroy = false
  }
}

resource "aws_iam_role" "tableflow_s3_access" {
  name        = local.tableflow_customer_role_name
  description = "Assumed by Confluent Tableflow to write Detroit Iceberg tables"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          AWS = confluent_provider_integration.tableflow_iceberg.aws[0].iam_role_arn
        }
        Action = "sts:AssumeRole"
        Condition = {
          StringEquals = {
            "sts:ExternalId" = confluent_provider_integration.tableflow_iceberg.aws[0].external_id
          }
        }
      },
      {
        Effect = "Allow"
        Principal = {
          AWS = confluent_provider_integration.tableflow_iceberg.aws[0].iam_role_arn
        }
        Action = "sts:TagSession"
      }
    ]
  })
}

resource "aws_iam_policy" "tableflow_s3_access" {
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
        Resource = aws_s3_bucket.tableflow_iceberg.arn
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
        Resource = "${aws_s3_bucket.tableflow_iceberg.arn}/*"
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "tableflow_s3_access" {
  role       = aws_iam_role.tableflow_s3_access.name
  policy_arn = aws_iam_policy.tableflow_s3_access.arn
}

resource "confluent_service_account" "tableflow_iceberg" {
  display_name = "detroit-transit-cluster-tableflow"
  description  = "Owns the Tableflow API key for Detroit Iceberg materialization"
}

resource "confluent_role_binding" "tableflow_iceberg_integration_owner" {
  principal   = "User:${confluent_service_account.tableflow_iceberg.id}"
  role_name   = "ResourceOwner"
  crn_pattern = "${data.confluent_environment.detroit.resource_name}/provider-integration=${confluent_provider_integration.tableflow_iceberg.id}"
}

resource "confluent_api_key" "tableflow_iceberg" {
  display_name = "detroit-transit-cluster-tableflow-api-key"
  description  = "Tableflow API key for Detroit Iceberg topics"

  owner {
    id          = confluent_service_account.tableflow_iceberg.id
    api_version = confluent_service_account.tableflow_iceberg.api_version
    kind        = confluent_service_account.tableflow_iceberg.kind
  }

  managed_resource {
    id          = "tableflow"
    api_version = "tableflow/v1"
    kind        = "Tableflow"

    environment {
      id = data.confluent_environment.detroit.id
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
  for_each      = local.tableflow_iceberg_topics
  display_name  = each.key
  table_formats = ["ICEBERG"]

  environment {
    id = data.confluent_environment.detroit.id
  }

  kafka_cluster {
    id = data.confluent_kafka_cluster.detroit.id
  }

  byob_aws {
    bucket_name             = aws_s3_bucket.tableflow_iceberg.bucket
    provider_integration_id = confluent_provider_integration.tableflow_iceberg.id
  }

  credentials {
    key    = confluent_api_key.tableflow_iceberg.id
    secret = confluent_api_key.tableflow_iceberg.secret
  }

  # The topics and Schema Registry subjects already exist on lkc-81owqp7.
  # This root does not manage those topic resources.

  depends_on = [
    aws_iam_role_policy_attachment.tableflow_s3_access,
    aws_s3_bucket_public_access_block.tableflow_iceberg,
    aws_s3_bucket_server_side_encryption_configuration.tableflow_iceberg,
  ]

  lifecycle {
    prevent_destroy = false
  }
}

output "tableflow_iceberg_bucket_name" {
  value = aws_s3_bucket.tableflow_iceberg.bucket
}

output "tableflow_provider_integration_id" {
  value = confluent_provider_integration.tableflow_iceberg.id
}

output "tableflow_customer_role_name" {
  value = local.tableflow_customer_role_name
}

output "tableflow_iceberg_topics" {
  value = sort(keys(confluent_tableflow_topic.iceberg))
}

output "tableflow_iceberg_table_paths" {
  description = "Storage paths once apply has created the tables. The spot check reads these."
  value = {
    for topic, topic_resource in confluent_tableflow_topic.iceberg :
    topic => topic_resource.table_path
  }
}
