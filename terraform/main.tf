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
  # Do not set tableflow_api_key here. A provider-level Tableflow key overrides
  # the resource credentials on confluent_tableflow_topic and hides rotation.
}

# Customer bucket and the Tableflow IAM role. us-east-1 matches the Kafka cluster.
# Credentials: AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY (or a profile).
# Tableflow plans fail closed when those are absent. See tableflow_iceberg.tf.
provider "aws" {
  region = "us-east-1"
}

# Detroit transit Confluent Cloud environment (Stream Governance for Schema Registry / Flink catalog)
resource "confluent_environment" "detroit_transit" {
  display_name = var.environment_name

  # Package is the provider ~> 2.0 declaration (the schema registry cluster
  # resource was removed). ADVANCED matches the 2026-12-13 console upgrade.
  # Cluster id, region, and package read-back: terraform/stream_governance.tf.
  # Live package is ADVANCED (environment read 2026-12-13T14:36Z).
  # Confluent cannot downgrade Advanced to Essentials without deleting the environment.
  # Business metadata, which this mesh uses, is an Advanced feature. Cost is BUDGET.md A3.
  stream_governance {
    package = "ADVANCED"
  }

  lifecycle {
    prevent_destroy = false
  }
}

# Standard Kafka cluster (RBAC-capable) for Detroit transit streams
resource "confluent_kafka_cluster" "detroit_transit" {
  display_name = var.cluster_name
  availability = var.cluster_availability
  cloud        = var.cloud_provider
  region       = var.region

  standard {}

  environment {
    id = confluent_environment.detroit_transit.id
  }

  lifecycle {
    prevent_destroy = false
  }
}

# Cluster admin service account — used for topic management via Kafka REST
resource "confluent_service_account" "detroit_transit_admin" {
  display_name = "${var.cluster_name}-admin"
  description  = "Admin service account for Detroit transit Kafka cluster"
}

resource "confluent_api_key" "detroit_transit_admin" {
  display_name = "${var.cluster_name}-admin-api-key"
  description  = "API key for Detroit transit cluster admin"

  owner {
    id          = confluent_service_account.detroit_transit_admin.id
    api_version = confluent_service_account.detroit_transit_admin.api_version
    kind        = confluent_service_account.detroit_transit_admin.kind
  }

  managed_resource {
    id          = confluent_kafka_cluster.detroit_transit.id
    api_version = confluent_kafka_cluster.detroit_transit.api_version
    kind        = confluent_kafka_cluster.detroit_transit.kind

    environment {
      id = confluent_environment.detroit_transit.id
    }
  }

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_role_binding" "detroit_transit_admin" {
  principal   = "User:${confluent_service_account.detroit_transit_admin.id}"
  role_name   = "CloudClusterAdmin"
  crn_pattern = confluent_kafka_cluster.detroit_transit.rbac_crn
}
