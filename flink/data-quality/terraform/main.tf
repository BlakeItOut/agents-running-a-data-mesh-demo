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

locals {
  # Flink infers a typed row from the registered ops JSON Schema. Derive its
  # payload type from the same contract instead of duplicating 50+ column types.
  envelope = jsondecode(file("${path.module}/../../../data-products/build-events/schemas/event-envelope.schema.json"))
  sql_types = {
    string  = "STRING"
    number  = "DOUBLE"
    integer = "BIGINT"
    boolean = "BOOLEAN"
    array   = "ARRAY<STRING NOT NULL>"
    object  = "ROW<>"
  }
  payload_type = "ROW<${join(", ", [
    for name, spec in local.envelope.properties.payload.properties :
    "`${name}` ${local.sql_types[spec.type]}"
  ])}>"
  populated_payload_fields = toset(["delivery", "freshness", "gardener", "reason", "signal", "title", "topic_name", "verdict"])
  payload_values = join(", ", [
    for name, spec in local.envelope.properties.payload.properties :
    contains(local.populated_payload_fields, name) ? "JSON_VALUE(envelope, '$.payload.${name}')" : "CAST(NULL AS ${local.sql_types[spec.type]})"
  ])
  statement = templatefile("${path.module}/../sink.sql.tftpl", {
    payload_type   = local.payload_type
    payload_values = local.payload_values
    assertions     = join("\n", ["WITH", trimspace(file("${path.module}/../live_sources.sql")), trimspace(file("${path.module}/../assertions.sql"))])
  })
}

resource "confluent_flink_statement" "ops_wire_format" {
  statement_name = "detroit-transit-data-quality-ops-wire-format"
  statement      = "ALTER TABLE `detroit.transit.ops.events` SET ('value.json-registry.id-encoding' = 'header')"
  properties = {
    "sql.current-catalog"  = var.flink.catalog
    "sql.current-database" = var.flink.database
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

resource "confluent_flink_statement" "data_quality" {
  depends_on     = [confluent_flink_statement.ops_wire_format]
  statement_name = "detroit-transit-data-quality"
  statement      = local.statement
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

output "statement_sha256" {
  value = sha256(trimspace(local.statement))
}
