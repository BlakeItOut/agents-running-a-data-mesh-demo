-- Detroit Transit Live — raw / enriched / alerts stream tables
-- Aligns with ingest/ddot_gtfsrt JSON shape and terraform/topics.tf.
-- Skip if Confluent already inferred compatible tables from the topics.

CREATE TABLE IF NOT EXISTS `detroit.transit.raw.vehicle_positions` (
  `entity_id` STRING,
  `agency_id` STRING,
  `is_deleted` BOOLEAN,
  `feed_timestamp` BIGINT,
  `ingest_ts` STRING,
  `vehicle_id` STRING,
  `trip_id` STRING,
  `route_id` STRING,
  `stop_id` STRING,
  `latitude` DOUBLE,
  `longitude` DOUBLE,
  `bearing` DOUBLE,
  `speed` DOUBLE,
  `timestamp` BIGINT,
  `current_stop_sequence` INT,
  `current_status` STRING,
  `congestion_level` STRING,
  `occupancy_status` STRING,
  `topic` STRING,
  `feed` STRING,
  `key` STRING,
  `event_time` AS TO_TIMESTAMP_LTZ(COALESCE(`timestamp`, `feed_timestamp`), 0),
  WATERMARK FOR `event_time` AS `event_time` - INTERVAL '30' SECOND
) WITH (
  'value.format' = 'json-registry',
  'key.format' = 'raw'
);

CREATE TABLE IF NOT EXISTS `detroit.transit.enriched.vehicle_positions` (
  `key` STRING,
  `vehicle_id` STRING,
  `trip_id` STRING,
  `route_id` STRING,
  `route_short_name` STRING,
  `route_long_name` STRING,
  `route_color` STRING,
  `stop_id` STRING,
  `stop_name` STRING,
  `stop_lat` DOUBLE,
  `stop_lon` DOUBLE,
  `latitude` DOUBLE,
  `longitude` DOUBLE,
  `bearing` DOUBLE,
  `speed` DOUBLE,
  `current_status` STRING,
  `agency_id` STRING,
  `entity_id` STRING,
  `feed_timestamp` BIGINT,
  `ingest_ts` STRING,
  `event_ts` TIMESTAMP_LTZ(3),
  `enriched_ts` TIMESTAMP_LTZ(3),
  WATERMARK FOR `event_ts` AS `event_ts` - INTERVAL '30' SECOND
) WITH (
  'value.format' = 'json-registry',
  'value.json-registry.id-encoding' = 'header',
  'key.format' = 'raw'
);

-- Service alerts: scaffold already maps GTFS-RT /alerts → this topic via the
-- DDOT poller (ingest/ddot_gtfsrt). Table DDL kept for Flink-side reads / joins.
CREATE TABLE IF NOT EXISTS `detroit.transit.service_alerts` (
  `entity_id` STRING,
  `agency_id` STRING,
  `is_deleted` BOOLEAN,
  `feed_timestamp` BIGINT,
  `ingest_ts` STRING,
  `cause` STRING,
  `effect` STRING,
  `header` STRING,
  `description` STRING,
  `topic` STRING,
  `feed` STRING,
  `key` STRING
) WITH (
  'value.format' = 'json-registry',
  'key.format' = 'raw'
);
