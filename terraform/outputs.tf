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
  description = "Detroit transit Kafka topic names"
  value       = sort([for t in confluent_kafka_topic.detroit_transit : t.topic_name])
}

output "quick_start_info" {
  description = "Non-sensitive connection summary for agents and local tooling"
  value = {
    environment_id    = confluent_environment.detroit_transit.id
    environment_name  = confluent_environment.detroit_transit.display_name
    cluster_id        = confluent_kafka_cluster.detroit_transit.id
    cluster_name      = confluent_kafka_cluster.detroit_transit.display_name
    bootstrap_servers = confluent_kafka_cluster.detroit_transit.bootstrap_endpoint
    flink_pool_id     = confluent_flink_compute_pool.detroit_transit.id
    topics            = sort([for t in confluent_kafka_topic.detroit_transit : t.topic_name])
  }
}
