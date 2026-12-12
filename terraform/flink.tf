# Flink compute pool for Detroit transit enrichment and Streaming Agents
resource "confluent_flink_compute_pool" "detroit_transit" {
  display_name = var.flink_compute_pool_name
  cloud        = var.cloud_provider
  region       = var.region
  max_cfu      = var.flink_max_cfu

  environment {
    id = confluent_environment.detroit_transit.id
  }

  lifecycle {
    prevent_destroy = false
  }
}
