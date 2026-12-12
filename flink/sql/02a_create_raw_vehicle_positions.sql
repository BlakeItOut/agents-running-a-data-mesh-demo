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
