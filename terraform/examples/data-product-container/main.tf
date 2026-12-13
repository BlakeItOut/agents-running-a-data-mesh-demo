terraform {
  required_version = ">= 1.0"

  required_providers {
    confluent = {
      source  = "confluentinc/confluent"
      version = "~> 2.0"
    }
  }
}

provider "confluent" {
  cloud_api_key    = var.confluent_cloud_api_key
  cloud_api_secret = var.confluent_cloud_api_secret
}

# Plan fixture for terraform/modules/data-product.
# Topic mesh.container.plan.sample is not a live Detroit topic.
# Do not apply this root. Applying it would create the sample topic and Schema Registry objects.

module "sample" {
  source = "../../modules/data-product"

  product_key         = "mesh_container_plan"
  environment_id      = var.environment_id
  kafka_cluster_id    = var.kafka_cluster_id
  kafka_rest_endpoint = var.kafka_rest_endpoint
  kafka_api_key       = var.kafka_api_key
  kafka_api_secret    = var.kafka_api_secret

  schema_registry_id            = var.schema_registry_id
  schema_registry_rest_endpoint = var.schema_registry_rest_endpoint
  schema_registry_api_key       = var.schema_registry_api_key
  schema_registry_api_secret    = var.schema_registry_api_secret

  cloud                     = "AWS"
  region                    = "us-east-1"
  stream_governance_package = "ESSENTIALS"
  enable_schema_rules       = false
  create_topics             = true

  topics = [
    {
      name       = "mesh.container.plan.sample"
      partitions = 1
      config = {
        "cleanup.policy" = "delete"
        "retention.ms"   = "86400000"
      }
      schema = file("${path.module}/schemas/sample-value.json")
      assertions = [
        {
          name = "record-id-present"
          expr = "message.record_id != null && size(message.record_id) > 0"
        }
      ]
    }
  ]

  tags = [
    {
      name        = "dp_mesh_container_plan"
      description = "Plan fixture tag for the data product container module."
    }
  ]

  business_metadata = {
    name        = "dp_mesh_container_plan"
    description = "Plan fixture business metadata."
    attributes = {
      owner     = "BlakeItOut"
      lifecycle = "draft"
    }
  }

  flink            = null
  lightning_tables = []
}
