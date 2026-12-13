terraform {
  required_providers {
    confluent = {
      source  = "confluentinc/confluent"
      version = "2.96.0"
    }
  }
}

# Deliberately isolated from the mesh root: this reconciles one statement, not
# the shared cluster, retention settings, Schema Registry subjects, or IAM.
variable "flink" {
  type = object({
    rest_endpoint = string
    organization  = string
    environment   = string
    compute_pool  = string
    principal     = string
    catalog       = string
    database      = string
  })
}

variable "flink_credentials" {
  type = object({
    key    = string
    secret = string
  })
  sensitive = true
}

resource "confluent_flink_statement" "data_quality" {
  statement_name = "detroit-transit-data-quality"
  statement = join("\n", [
    "INSERT INTO `detroit.transit.ops.events` (`key`, val)",
    "WITH",
    trimspace(file("${path.module}/../live_sources.sql")),
    trimspace(file("${path.module}/../assertions.sql")),
  ])
  properties = {
    "sql.current-catalog"  = var.flink.catalog
    "sql.current-database" = var.flink.database
    "sql.local-time-zone"  = "UTC"
  }
  rest_endpoint = var.flink.rest_endpoint
  organization {
    id = var.flink.organization
  }
  environment {
    id = var.flink.environment
  }
  compute_pool {
    id = var.flink.compute_pool
  }
  principal {
    id = var.flink.principal
  }
  credentials {
    key    = var.flink_credentials.key
    secret = var.flink_credentials.secret
  }
}
