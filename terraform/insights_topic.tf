# Streaming Agent topics. Flink creates these as upsert tables
# (cleanup.policy=compact, retention.ms=-1). Declared here so plan can
# reconcile them. They are not in terraform/topics.tf: that file is on the
# flink-statements workflow path, and a full apply still wants to change
# enriched retention (BACKLOG item 20).
#
# Import after Flink has created the topic, before apply:
#   terraform import 'confluent_kafka_topic.detroit_transit_agent["detroit.transit.insight_input"]' lkc-81owqp7/detroit.transit.insight_input
#   terraform import 'confluent_kafka_topic.detroit_transit_agent["detroit.transit.insights"]' lkc-81owqp7/detroit.transit.insights

resource "confluent_kafka_topic" "detroit_transit_agent" {
  for_each = toset([
    "detroit.transit.insight_input",
    "detroit.transit.insights",
  ])

  kafka_cluster {
    id = confluent_kafka_cluster.detroit_transit.id
  }

  topic_name       = each.key
  partitions_count = var.topic_partitions
  rest_endpoint    = confluent_kafka_cluster.detroit_transit.rest_endpoint

  # Match Flink PRIMARY KEY tables, not the 7-day delete config on the raw topics.
  config = {
    "cleanup.policy" = "compact"
    "retention.ms"   = "-1"
    "segment.ms"     = "604800000"
  }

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
