# Detroit transit Kafka topics — raw / enriched positions, alerts, data products

locals {
  detroit_transit_topics = toset([
    "detroit.transit.raw.vehicle_positions",
    "detroit.transit.enriched.vehicle_positions",
    "detroit.transit.service_alerts",
    "detroit.transit.data_products",
  ])
}

resource "confluent_kafka_topic" "detroit_transit" {
  for_each = local.detroit_transit_topics

  kafka_cluster {
    id = confluent_kafka_cluster.detroit_transit.id
  }

  topic_name       = each.key
  partitions_count = var.topic_partitions
  rest_endpoint    = confluent_kafka_cluster.detroit_transit.rest_endpoint

  config = var.topic_config

  credentials {
    key    = confluent_api_key.detroit_transit_admin.id
    secret = confluent_api_key.detroit_transit_admin.secret
  }

  lifecycle {
    prevent_destroy = false
  }

  depends_on = [
    confluent_role_binding.detroit_transit_admin
  ]
}
