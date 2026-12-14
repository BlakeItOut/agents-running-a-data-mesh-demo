# Stream Governance for the Detroit mesh.
# Subjects, BACKWARD compatibility, tags, and DataProduct business metadata
# come from schemas/registry/topics.json. Flink-owned Avro/JSON subjects are
# registered only after their live schema text is copied into that registry
# (register = false until then) so apply does not evolve a running statement.
#
# Targeted apply (does not create insight topics or touch unrelated drift):
#   gh workflow run terraform.yml --ref <branch> -f mode=plan \
#     -f targets="confluent_service_account.schema_governance confluent_role_binding.schema_governance_environment_admin confluent_role_binding.schema_governance_data_steward confluent_api_key.schema_registry confluent_schema.governed confluent_subject_config.governed confluent_tag.mesh confluent_tag_binding.topic confluent_tag_binding.schema confluent_business_metadata.data_product confluent_business_metadata_binding.topic"
#   Review the plan, then the same command with -f mode=apply.
#
# Broker schema validation is not set. Standard cluster lkc-81owqp7 does not
# keep confluent.value.schema.validation.

locals {
  governance = jsondecode(file("${path.module}/../schemas/registry/topics.json"))

  governed_schemas = {
    for entry in local.governance.topics :
    entry.subject => entry if entry.register
  }

  catalog_topics = {
    for entry in local.governance.topics :
    entry.topic => entry if entry.bind_catalog
  }

  topic_tag_bindings = {
    for pair in flatten([
      for entry in local.governance.topics : [
        for tag in entry.tags : {
          topic = entry.topic
          tag   = tag
        }
      ] if entry.bind_catalog
    ]) : "${pair.topic}__${pair.tag}" => pair
  }

  schema_tag_bindings = {
    for pair in flatten([
      for entry in local.governance.topics : [
        for tag in entry.tags : {
          subject = entry.subject
          tag     = tag
        }
      ] if entry.register
    ]) : "${pair.subject}__${pair.tag}" => pair
  }
}

data "confluent_schema_registry_cluster" "detroit" {
  environment {
    id = confluent_environment.detroit_transit.id
  }

  depends_on = [
    confluent_environment.detroit_transit,
    confluent_kafka_cluster.detroit_transit,
  ]
}

resource "confluent_service_account" "schema_governance" {
  display_name = "${var.cluster_name}-schema-governance"
  description  = "Registers Detroit mesh schemas and Stream Catalog tags"
}

# Schema Registry clusters reject DeveloperWrite and ResourceOwner at this scope.
# EnvironmentAdmin on the environment is the role that can register schemas here,
# same pattern as the Flink statements runner.
resource "confluent_role_binding" "schema_governance_environment_admin" {
  principal   = "User:${confluent_service_account.schema_governance.id}"
  role_name   = "EnvironmentAdmin"
  crn_pattern = confluent_environment.detroit_transit.resource_name
}

resource "confluent_role_binding" "schema_governance_data_steward" {
  principal   = "User:${confluent_service_account.schema_governance.id}"
  role_name   = "DataSteward"
  crn_pattern = confluent_environment.detroit_transit.resource_name
}

resource "confluent_api_key" "schema_registry" {
  display_name = "${var.cluster_name}-schema-registry-api-key"
  description  = "Schema Registry key for Detroit mesh schema and catalog writes"

  owner {
    id          = confluent_service_account.schema_governance.id
    api_version = confluent_service_account.schema_governance.api_version
    kind        = confluent_service_account.schema_governance.kind
  }

  managed_resource {
    id          = data.confluent_schema_registry_cluster.detroit.id
    api_version = data.confluent_schema_registry_cluster.detroit.api_version
    kind        = data.confluent_schema_registry_cluster.detroit.kind

    environment {
      id = confluent_environment.detroit_transit.id
    }
  }

  depends_on = [
    confluent_role_binding.schema_governance_environment_admin,
    confluent_role_binding.schema_governance_data_steward,
  ]

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_schema" "governed" {
  for_each = local.governed_schemas

  schema_registry_cluster {
    id = data.confluent_schema_registry_cluster.detroit.id
  }
  rest_endpoint = data.confluent_schema_registry_cluster.detroit.rest_endpoint
  subject_name  = each.key
  format        = each.value.format
  # file() keeps Avro field order. Schema Registry normalizes JSON whitespace.
  schema = file("${path.module}/../${each.value.schema_file}")
  # The Schema Registry API key is created in this same apply, so plan cannot
  # call Schema Registry to validate yet. Apply still validates.
  skip_validation_during_plan = true

  credentials {
    key    = confluent_api_key.schema_registry.id
    secret = confluent_api_key.schema_registry.secret
  }

  lifecycle {
    prevent_destroy = false
    # Imported subjects already exist. A credential or endpoint diff must not
    # delete and recreate the schema Flink is writing.
    ignore_changes = [credentials, rest_endpoint, schema_registry_cluster]
  }
}

resource "confluent_subject_config" "governed" {
  for_each = local.governed_schemas

  schema_registry_cluster {
    id = data.confluent_schema_registry_cluster.detroit.id
  }
  rest_endpoint       = data.confluent_schema_registry_cluster.detroit.rest_endpoint
  subject_name        = each.key
  compatibility_level = each.value.compatibility

  credentials {
    key    = confluent_api_key.schema_registry.id
    secret = confluent_api_key.schema_registry.secret
  }

  depends_on = [
    confluent_schema.governed,
  ]

  lifecycle {
    ignore_changes = [credentials, rest_endpoint, schema_registry_cluster]
  }
}

resource "confluent_tag" "mesh" {
  for_each = local.governance.tags

  schema_registry_cluster {
    id = data.confluent_schema_registry_cluster.detroit.id
  }
  rest_endpoint = data.confluent_schema_registry_cluster.detroit.rest_endpoint
  name          = each.key
  description   = each.value

  credentials {
    key    = confluent_api_key.schema_registry.id
    secret = confluent_api_key.schema_registry.secret
  }

  depends_on = [
    confluent_role_binding.schema_governance_data_steward,
  ]

  lifecycle {
    ignore_changes = [credentials, rest_endpoint, schema_registry_cluster]
  }
}

resource "confluent_tag_binding" "topic" {
  for_each = local.topic_tag_bindings

  schema_registry_cluster {
    id = data.confluent_schema_registry_cluster.detroit.id
  }
  rest_endpoint = data.confluent_schema_registry_cluster.detroit.rest_endpoint
  tag_name      = each.value.tag
  entity_name   = "${data.confluent_schema_registry_cluster.detroit.id}:${confluent_kafka_cluster.detroit_transit.id}:${each.value.topic}"
  entity_type   = "kafka_topic"

  credentials {
    key    = confluent_api_key.schema_registry.id
    secret = confluent_api_key.schema_registry.secret
  }

  depends_on = [
    confluent_tag.mesh,
  ]

  lifecycle {
    ignore_changes = [credentials, rest_endpoint, schema_registry_cluster]
  }
}

resource "confluent_tag_binding" "schema" {
  for_each = local.schema_tag_bindings

  schema_registry_cluster {
    id = data.confluent_schema_registry_cluster.detroit.id
  }
  rest_endpoint = data.confluent_schema_registry_cluster.detroit.rest_endpoint
  tag_name      = each.value.tag
  entity_name   = "${data.confluent_schema_registry_cluster.detroit.id}:.:${confluent_schema.governed[each.value.subject].schema_identifier}"
  entity_type   = "sr_schema"

  credentials {
    key    = confluent_api_key.schema_registry.id
    secret = confluent_api_key.schema_registry.secret
  }

  depends_on = [
    confluent_tag.mesh,
  ]

  lifecycle {
    ignore_changes = [credentials, rest_endpoint, schema_registry_cluster]
  }
}

resource "confluent_business_metadata" "data_product" {
  schema_registry_cluster {
    id = data.confluent_schema_registry_cluster.detroit.id
  }
  rest_endpoint = data.confluent_schema_registry_cluster.detroit.rest_endpoint
  name          = "DataProduct"
  description   = "ODPS product fields for Detroit mesh topics and schemas"

  attribute_definition {
    name        = "product_name"
    is_optional = false
    description = "ODPS product name"
  }
  attribute_definition {
    name        = "domain"
    is_optional = false
    description = "ODPS domain"
  }
  attribute_definition {
    name        = "owner"
    is_optional = false
    description = "Product owner from the ODPS or ODCS team"
  }
  attribute_definition {
    name        = "contract_ref"
    is_optional = false
    description = "ODCS contract or producer the schema was reconciled to"
  }
  attribute_definition {
    name        = "purpose"
    is_optional = false
    description = "Why the topic exists"
  }

  credentials {
    key    = confluent_api_key.schema_registry.id
    secret = confluent_api_key.schema_registry.secret
  }

  depends_on = [
    confluent_role_binding.schema_governance_data_steward,
  ]

  lifecycle {
    ignore_changes = [credentials, rest_endpoint, schema_registry_cluster]
  }
}

resource "confluent_business_metadata_binding" "topic" {
  for_each = local.catalog_topics

  schema_registry_cluster {
    id = data.confluent_schema_registry_cluster.detroit.id
  }
  rest_endpoint          = data.confluent_schema_registry_cluster.detroit.rest_endpoint
  business_metadata_name = confluent_business_metadata.data_product.name
  entity_name            = "${data.confluent_schema_registry_cluster.detroit.id}:${confluent_kafka_cluster.detroit_transit.id}:${each.key}"
  entity_type            = "kafka_topic"
  attributes = {
    product_name = each.value.product_name
    domain       = each.value.domain
    owner        = each.value.owner
    contract_ref = each.value.contract_ref
    purpose      = each.value.purpose
  }

  credentials {
    key    = confluent_api_key.schema_registry.id
    secret = confluent_api_key.schema_registry.secret
  }

  lifecycle {
    ignore_changes = [credentials, rest_endpoint, schema_registry_cluster]
  }
}
