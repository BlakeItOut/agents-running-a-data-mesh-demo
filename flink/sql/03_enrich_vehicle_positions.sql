-- detroit-transit-enrich-vehicle-positions
-- Existing enriched topic is inferred with Kafka key BYTES. CREATE OR ALTER cannot
-- change persisted key BYTES→STRING; keep key as BYTES and encode the string id.
-- Confluent Flink SQL dialect does not support PROCTIME(); regular join to dim views.
CREATE OR ALTER MATERIALIZED TABLE `detroit.transit.enriched.vehicle_positions` (
  `key` BYTES,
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
  `enriched_ts` TIMESTAMP_LTZ(3)
) AS
SELECT
  CAST(COALESCE(v.`vehicle_id`, v.`entity_id`, v.`key`) AS BYTES) AS `key`,
  v.`vehicle_id`,
  v.`trip_id`,
  v.`route_id`,
  r.`route_short_name`,
  r.`route_long_name`,
  r.`route_color`,
  v.`stop_id`,
  s.`stop_name`,
  s.`stop_lat`,
  s.`stop_lon`,
  v.`latitude`,
  v.`longitude`,
  v.`bearing`,
  v.`speed`,
  v.`current_status`,
  v.`agency_id`,
  v.`entity_id`,
  v.`feed_timestamp`,
  v.`ingest_ts`,
  COALESCE(
    TO_TIMESTAMP_LTZ(v.`timestamp`, 0),
    TO_TIMESTAMP_LTZ(v.`feed_timestamp`, 0),
    CURRENT_TIMESTAMP
  ) AS `event_ts`,
  CURRENT_TIMESTAMP AS `enriched_ts`
FROM `detroit_transit_raw_vehicle_positions_typed` AS v
LEFT JOIN `detroit_transit_dim_gtfs_routes_typed` AS r
  ON v.`route_id` = r.`key`
LEFT JOIN `detroit_transit_dim_gtfs_stops_typed` AS s
  ON v.`stop_id` = s.`key`
WHERE v.`is_deleted` IS DISTINCT FROM TRUE;
