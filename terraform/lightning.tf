# Lightning Table (RTCE) on the enriched vehicle-positions stream.
# Already live. Declared here so a later full apply does not delete it.
# Billed on BUDGET.md line B3 (CCU + storage), not Flink statement CFU.
# prevent_destroy is false so contest teardown can disable the table.
# A Flink materialized table is not this resource.

resource "confluent_rtce_topic" "enriched_vehicle_positions" {
  cloud       = var.cloud_provider
  region      = var.region
  topic_name  = "detroit.transit.enriched.vehicle_positions"
  description = "Detroit DDOT GTFS-RT vehicle positions after the Flink join to static GTFS routes and stops. One row per vehicle update on detroit.transit.enriched.vehicle_positions, with route name, stop name, coordinates, and feed time. Use for current-position lookups."

  environment {
    id = confluent_environment.detroit_transit.id
  }

  kafka_cluster {
    id = confluent_kafka_cluster.detroit_transit.id
  }

  depends_on = [
    confluent_kafka_topic.detroit_transit["detroit.transit.enriched.vehicle_positions"],
  ]

  lifecycle {
    prevent_destroy = false
  }
}
