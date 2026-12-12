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
