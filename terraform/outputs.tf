output "environment_id" {
  description = "Confluent Cloud environment ID"
  value       = confluent_environment.detroit_transit.id
}

output "environment_name" {
  description = "Confluent Cloud environment display name"
  value       = confluent_environment.detroit_transit.display_name
}

output "kafka_cluster_id" {
  description = "Kafka cluster ID"
  value       = confluent_kafka_cluster.detroit_transit.id
}

output "kafka_cluster_name" {
  description = "Kafka cluster display name"
  value       = confluent_kafka_cluster.detroit_transit.display_name
}

output "kafka_bootstrap_endpoint" {
  description = "Kafka bootstrap servers (BOOTSTRAP_SERVERS for MCP / clients)"
  value       = confluent_kafka_cluster.detroit_transit.bootstrap_endpoint
}

output "kafka_rest_endpoint" {
  description = "Kafka REST endpoint"
  value       = confluent_kafka_cluster.detroit_transit.rest_endpoint
}

output "cluster_admin_api_key" {
  description = "Cluster admin API key (KAFKA_API_KEY)"
  value       = confluent_api_key.detroit_transit_admin.id
  sensitive   = true
}

output "cluster_admin_api_secret" {
  description = "Cluster admin API secret (KAFKA_API_SECRET)"
  value       = confluent_api_key.detroit_transit_admin.secret
  sensitive   = true
}

output "flink_compute_pool_id" {
  description = "Flink compute pool ID (FLINK_COMPUTE_POOL_ID)"
  value       = confluent_flink_compute_pool.detroit_transit.id
}

output "flink_compute_pool_name" {
  description = "Flink compute pool display name"
  value       = confluent_flink_compute_pool.detroit_transit.display_name
}

output "topic_names" {
  description = "Detroit transit Kafka topic names (stream + dimension)"
  value = sort(concat(
    [for t in confluent_kafka_topic.detroit_transit : t.topic_name],
    [for t in confluent_kafka_topic.detroit_dims : t.topic_name],
  ))
}

output "flink_rest_endpoint" {
  description = "Flink region REST endpoint"
  value       = data.confluent_flink_region.main.rest_endpoint
}

output "organization_id" {
  description = "Confluent Cloud organization ID (Flink Statements API path)"
  value       = data.confluent_organization.main.id
}

output "flink_api_key" {
  description = "Flink statement-manager API key (FLINK_API_KEY); empty when statements disabled"
  value       = var.enable_flink_statements ? confluent_api_key.flink_statement_manager[0].id : null
  sensitive   = true
}

output "flink_api_secret" {
  description = "Flink statement-manager API secret (FLINK_API_SECRET); empty when statements disabled"
  value       = var.enable_flink_statements ? confluent_api_key.flink_statement_manager[0].secret : null
  sensitive   = true
}

output "flink_statements_runner_id" {
  description = "Service account principal that runs Flink statements"
  value       = var.enable_flink_statements ? confluent_service_account.flink_statements_runner[0].id : null
}

output "flink_enrich_statement_name" {
  description = "Continuous enrichment Flink statement name (empty when Flink IAM disabled)"
  value       = var.enable_flink_statements ? "detroit-transit-enrich-vehicle-positions" : null
}

output "tableflow_iceberg_bucket_name" {
  description = "Customer S3 bucket for Tableflow Iceberg in AWS us-east-1. Null when Tableflow is disabled."
  value       = try(aws_s3_bucket.tableflow_iceberg[0].bucket, null)
}

output "tableflow_provider_integration_id" {
  description = "Confluent provider integration that assumes the customer Tableflow IAM role."
  value       = try(confluent_provider_integration.tableflow_iceberg[0].id, null)
}

output "tableflow_customer_role_name" {
  description = "IAM role name Tableflow assumes. The role ARN is what the provider integration trusts."
  value       = var.enable_tableflow_iceberg ? local.tableflow_customer_role_name : null
}

output "tableflow_iceberg_topics" {
  description = "Kafka topics materialized to Apache Iceberg."
  value       = sort(keys(confluent_tableflow_topic.iceberg))
}

output "tableflow_iceberg_table_paths" {
  description = "Storage paths of the Iceberg tables. The spot check reads these once apply has created them."
  value = {
    for topic, topic_resource in confluent_tableflow_topic.iceberg :
    topic => topic_resource.table_path
  }
}

output "lightning_table_topic" {
  description = "Topic with a Lightning Table (RTCE) enabled"
  value       = confluent_rtce_topic.enriched_vehicle_positions.topic_name
}

output "schema_registry_id" {
  description = "Schema Registry cluster ID for env detroit-transit-mesh"
  value       = data.confluent_schema_registry_cluster.detroit.id
}

output "schema_registry_api_key" {
  description = "Schema Registry API key for governance writes"
  value       = confluent_api_key.schema_registry.id
  sensitive   = true
}

output "schema_registry_api_secret" {
  description = "Schema Registry API secret for governance writes"
  value       = confluent_api_key.schema_registry.secret
  sensitive   = true
}

output "governed_schema_subjects" {
  description = "Schema Registry subjects Terraform registers"
  value       = sort(keys(confluent_schema.governed))
}

output "quick_start_info" {
  description = "Non-sensitive connection summary for agents and local tooling"
  value = {
    environment_id                = confluent_environment.detroit_transit.id
    environment_name              = confluent_environment.detroit_transit.display_name
    cluster_id                    = confluent_kafka_cluster.detroit_transit.id
    cluster_name                  = confluent_kafka_cluster.detroit_transit.display_name
    bootstrap_servers             = confluent_kafka_cluster.detroit_transit.bootstrap_endpoint
    flink_pool_id                 = confluent_flink_compute_pool.detroit_transit.id
    flink_rest                    = data.confluent_flink_region.main.rest_endpoint
    schema_registry_id            = data.confluent_schema_registry_cluster.detroit_transit.id
    schema_registry_region        = data.confluent_schema_registry_cluster.detroit_transit.region
    schema_registry_package       = data.confluent_schema_registry_cluster.detroit_transit.package
    schema_registry_rest_endpoint = data.confluent_schema_registry_cluster.detroit_transit.rest_endpoint
    topics = sort(concat(
      [for t in confluent_kafka_topic.detroit_transit : t.topic_name],
      [for t in confluent_kafka_topic.detroit_dims : t.topic_name],
    ))
  }
}
