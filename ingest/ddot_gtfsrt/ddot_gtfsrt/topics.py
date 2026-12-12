"""Kafka topic names aligned with terraform/topics.tf on main.

Declared Terraform topics (PR #33 scaffold):
  - detroit.transit.raw.vehicle_positions
  - detroit.transit.enriched.vehicle_positions  (Flink output; not written here)
  - detroit.transit.service_alerts
  - detroit.transit.data_products               (product registry; not written here)

Trip updates are decoded and emitted under a provisional raw topic name so the
file/stdout sinks work end-to-end before Terraform adds the topic.
"""

from __future__ import annotations

# Feeds → topic mapping for this poller
TOPIC_VEHICLE_POSITIONS = "detroit.transit.raw.vehicle_positions"
TOPIC_SERVICE_ALERTS = "detroit.transit.service_alerts"
TOPIC_TRIP_UPDATES = "detroit.transit.raw.trip_updates"  # provisional; not in terraform yet

FEED_VEHICLES = "vehicles"
FEED_TRIPS = "trips"
FEED_ALERTS = "alerts"

FEED_TO_TOPIC: dict[str, str] = {
    FEED_VEHICLES: TOPIC_VEHICLE_POSITIONS,
    FEED_TRIPS: TOPIC_TRIP_UPDATES,
    FEED_ALERTS: TOPIC_SERVICE_ALERTS,
}

# Topics declared in terraform/topics.tf that this poller may publish to
TERRAFORM_PUBLISH_TOPICS: frozenset[str] = frozenset(
    {
        TOPIC_VEHICLE_POSITIONS,
        TOPIC_SERVICE_ALERTS,
    }
)

DEFAULT_FEED_URLS: dict[str, str] = {
    FEED_VEHICLES: "https://www.myddotbus.com/gtfsrt/vehicles",
    FEED_TRIPS: "https://www.myddotbus.com/gtfsrt/trips",
    FEED_ALERTS: "https://www.myddotbus.com/gtfsrt/alerts",
}

AGENCY_ID = "DDOT"
