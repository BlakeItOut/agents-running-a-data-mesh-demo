# Detroit streaming topics, plus compacted static GTFS dimensions for Flink joins.

locals {
  detroit_stream_topics = toset([
    "detroit.transit.raw.vehicle_positions",
    "detroit.transit.enriched.vehicle_positions",
    "detroit.transit.service_alerts",
    "detroit.transit.data_products",
    # Ops event backbone (gardeners/builders). Dedicated topic — not data_products.
    "detroit.transit.ops.events",
    "detroit.civic.open311.requests",
  ])

  detroit_dim_topics = toset([
    "detroit.transit.dim.gtfs_routes",
    "detroit.transit.dim.gtfs_stops",
  ])
}

resource "confluent_kafka_topic" "detroit_transit" {
  for_each = local.detroit_stream_topics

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

# Compacted SCD topics for static GTFS routes/stops (Flink temporal joins)
resource "confluent_kafka_topic" "detroit_dims" {
  for_each = local.detroit_dim_topics

  kafka_cluster {
    id = confluent_kafka_cluster.detroit_transit.id
  }

  topic_name = each.key
  # routes are tiny; stops ~5k — both fine at default partition count
  partitions_count = var.topic_partitions
  rest_endpoint    = confluent_kafka_cluster.detroit_transit.rest_endpoint

  config = var.dim_topic_config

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
