-- Detroit Transit Live — stream tables (raw / enriched / alerts)
-- Catalog: detroit-transit-mesh  Database: detroit-transit-cluster
-- Prefer the per-statement files (02a/02b/02c) for Terraform / API deploy.

-- detroit-transit-raw-vehicle-positions
-- Append stream over plain JSON GTFS-RT envelopes. raw key requires DISTRIBUTED BY.
CREATE TABLE IF NOT EXISTS `detroit.transit.raw.vehicle_positions` (
  `key` STRING,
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
  `event_time` AS TO_TIMESTAMP_LTZ(COALESCE(`timestamp`, `feed_timestamp`), 0),
  WATERMARK FOR `event_time` AS `event_time` - INTERVAL '30' SECOND
) DISTRIBUTED BY HASH(`key`) INTO 6 BUCKETS
WITH (
  'value.format' = 'json-registry',
  'key.format' = 'raw'
);

-- detroit-transit-enriched-vehicle-positions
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
) DISTRIBUTED BY HASH(`key`) INTO 6 BUCKETS
WITH (
  'value.format' = 'json-registry',
  'value.json-registry.id-encoding' = 'header',
  'key.format' = 'raw'
);

-- detroit-transit-service-alerts-table
CREATE TABLE IF NOT EXISTS `detroit.transit.service_alerts` (
  `key` STRING,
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
  `feed` STRING
) DISTRIBUTED BY HASH(`key`) INTO 6 BUCKETS
WITH (
  'value.format' = 'json-registry',
  'key.format' = 'raw'
);
