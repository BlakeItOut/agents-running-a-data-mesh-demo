# Schema Registry cluster for environment detroit-transit-mesh (env-n9y8kv).
#
# confluent provider ~> 2.0 removed the confluent_schema_registry_cluster
# resource. Stream Governance package is declared on
# confluent_environment.detroit_transit.stream_governance in main.tf.
# This data source is the provider-correct cluster wiring: plan reads id,
# region, and package from the Cloud srcm/v3 cluster (no second cluster,
# no import). Live read-back 2026-12-13: lsrc-yoxm98j, us-east-1, ADVANCED.

data "confluent_schema_registry_cluster" "detroit_transit" {
  id = "lsrc-yoxm98j"

  environment {
    id = confluent_environment.detroit_transit.id
  }

  lifecycle {
    postcondition {
      condition     = self.package == "ADVANCED" && self.region == "us-east-1"
      error_message = "Schema Registry cluster lsrc-yoxm98j must stay package ADVANCED in us-east-1. Refusing a plan that would describe any other package or region."
    }
  }
}

output "schema_registry_cluster_id" {
  description = "Schema Registry cluster ID for detroit-transit-mesh"
  value       = data.confluent_schema_registry_cluster.detroit_transit.id
}

output "schema_registry_region" {
  description = "Schema Registry cluster region"
  value       = data.confluent_schema_registry_cluster.detroit_transit.region
}

output "schema_registry_package" {
  description = "Stream Governance package reported by the Schema Registry cluster"
  value       = data.confluent_schema_registry_cluster.detroit_transit.package
}

output "schema_registry_rest_endpoint" {
  description = "Schema Registry REST endpoint"
  value       = data.confluent_schema_registry_cluster.detroit_transit.rest_endpoint
}

output "schema_registry_catalog_endpoint" {
  description = "Stream Catalog HTTP endpoint unlocked with the Advanced package"
  value       = data.confluent_schema_registry_cluster.detroit_transit.catalog_endpoint
}
