# Detroit transit Kafka topics — raw / enriched positions, alerts, data products,
# plus compacted static GTFS dimension topics for Flink enrichment joins.

locals {
  detroit_transit_topics = toset([
    "detroit.transit.raw.vehicle_positions",
    "detroit.transit.enriched.vehicle_positions",
    "detroit.transit.service_alerts",
    "detroit.transit.data_products",
    # Ops event backbone (gardeners/builders). Dedicated topic — not data_products.
    "detroit.transit.ops.events",
  ])

  detroit_dim_topics = toset([
    "detroit.transit.dim.gtfs_routes",
    "detroit.transit.dim.gtfs_stops",
    # Equality lookup for nearest stop on a route. Built by
    # tools/dimensions/publish_route_stop_cells.py. Do not terraform apply
    # this root while main.tf still says stream_governance ESSENTIALS:
    # the live environment is ADVANCED and an apply would try to downgrade it.
    "detroit.transit.dim.gtfs_route_stop_cell",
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
