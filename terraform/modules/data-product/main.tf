locals {
  topic_map = { for topic in var.topics : topic.name => topic }

  # Keep flink attribute access off a null object. Empty statements create nothing.
  flink = var.flink == null ? {
    rest_endpoint   = ""
    organization_id = ""
    environment_id  = ""
    compute_pool_id = ""
    principal_id    = ""
    api_key         = ""
    api_secret      = ""
    catalog         = ""
    database        = ""
    statements      = []
  } : var.flink
}

resource "confluent_schema" "value" {
  for_each = local.topic_map

  schema_registry_cluster {
    id = var.schema_registry_id
  }
  rest_endpoint               = var.schema_registry_rest_endpoint
  subject_name                = "${each.key}-value"
  format                      = "JSON"
  schema                      = each.value.schema
  skip_validation_during_plan = true

  dynamic "ruleset" {
    for_each = var.enable_schema_rules && length(each.value.assertions) > 0 ? [1] : []
    content {
      dynamic "domain_rules" {
        for_each = each.value.assertions
        content {
          name       = domain_rules.value.name
          kind       = "CONDITION"
          type       = "CEL"
          mode       = "WRITE"
          expr       = domain_rules.value.expr
          on_failure = "ERROR"
        }
      }
    }
  }

  credentials {
    key    = var.schema_registry_api_key
    secret = var.schema_registry_api_secret
  }

  lifecycle {
    prevent_destroy = false
    precondition {
      condition     = !var.enable_schema_rules || var.stream_governance_package == "ADVANCED"
      error_message = "Schema rulesets require stream_governance_package ADVANCED. Essentials keeps assertions in quality/assertions.yaml and turns on topic schema validation instead."
    }
  }
}

resource "confluent_subject_config" "value" {
  for_each = local.topic_map

  schema_registry_cluster {
    id = var.schema_registry_id
  }
  rest_endpoint       = var.schema_registry_rest_endpoint
  subject_name        = "${each.key}-value"
  compatibility_level = "BACKWARD"

  credentials {
    key    = var.schema_registry_api_key
    secret = var.schema_registry_api_secret
  }

  depends_on = [confluent_schema.value]

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_kafka_topic" "owned" {
  for_each = var.create_topics ? local.topic_map : {}

  kafka_cluster {
    id = var.kafka_cluster_id
  }

  topic_name       = each.key
  partitions_count = each.value.partitions
  rest_endpoint    = var.kafka_rest_endpoint

  config = merge(each.value.config, {
    "confluent.value.schema.validation" = "true"
  })

  credentials {
    key    = var.kafka_api_key
    secret = var.kafka_api_secret
  }

  depends_on = [confluent_schema.value]

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_tag" "product" {
  for_each = { for tag in var.tags : tag.name => tag }

  name        = each.value.name
  description = each.value.description

  schema_registry_cluster {
    id = var.schema_registry_id
  }
  rest_endpoint = var.schema_registry_rest_endpoint

  credentials {
    key    = var.schema_registry_api_key
    secret = var.schema_registry_api_secret
  }

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_tag_binding" "topic" {
  for_each = {
    for pair in setproduct(keys(confluent_tag.product), keys(local.topic_map)) :
    "${pair[0]}|${pair[1]}" => {
      tag   = pair[0]
      topic = pair[1]
    }
  }

  schema_registry_cluster {
    id = var.schema_registry_id
  }
  rest_endpoint = var.schema_registry_rest_endpoint
  tag_name      = confluent_tag.product[each.value.tag].name
  entity_name   = "${var.schema_registry_id}:${var.kafka_cluster_id}:${each.value.topic}"
  entity_type   = "kafka_topic"

  credentials {
    key    = var.schema_registry_api_key
    secret = var.schema_registry_api_secret
  }

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_business_metadata" "product" {
  name        = var.business_metadata.name
  description = var.business_metadata.description

  dynamic "attribute_definition" {
    for_each = keys(var.business_metadata.attributes)
    content {
      name        = attribute_definition.value
      is_optional = true
    }
  }

  schema_registry_cluster {
    id = var.schema_registry_id
  }
  rest_endpoint = var.schema_registry_rest_endpoint

  credentials {
    key    = var.schema_registry_api_key
    secret = var.schema_registry_api_secret
  }

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_business_metadata_binding" "topic" {
  for_each = local.topic_map

  schema_registry_cluster {
    id = var.schema_registry_id
  }
  rest_endpoint          = var.schema_registry_rest_endpoint
  business_metadata_name = confluent_business_metadata.product.name
  entity_name            = "${var.schema_registry_id}:${var.kafka_cluster_id}:${each.key}"
  entity_type            = "kafka_topic"
  attributes             = var.business_metadata.attributes

  credentials {
    key    = var.schema_registry_api_key
    secret = var.schema_registry_api_secret
  }

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_flink_statement" "product" {
  for_each = { for statement in local.flink.statements : statement.name => statement }

  statement_name = each.key
  statement      = each.value.sql

  properties = {
    "sql.current-catalog"  = local.flink.catalog
    "sql.current-database" = local.flink.database
  }

  rest_endpoint = local.flink.rest_endpoint

  organization {
    id = local.flink.organization_id
  }
  environment {
    id = local.flink.environment_id
  }
  compute_pool {
    id = local.flink.compute_pool_id
  }
  principal {
    id = local.flink.principal_id
  }
  credentials {
    key    = local.flink.api_key
    secret = local.flink.api_secret
  }

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_rtce_topic" "lightning" {
  for_each = { for table in var.lightning_tables : table.topic_name => table }

  cloud       = var.cloud
  region      = var.region
  topic_name  = each.value.topic_name
  description = each.value.description

  environment {
    id = var.environment_id
  }
  kafka_cluster {
    id = var.kafka_cluster_id
  }

  lifecycle {
    prevent_destroy = false
  }
}
