-- detroit-transit-enrich-vehicle-positions-upsert
-- Existing enriched topic is inferred with Kafka key BYTES. CREATE OR ALTER cannot
-- change persisted key BYTES→STRING; keep key as BYTES and encode the string id.
-- No CURRENT_TIMESTAMP: upsert/changelog joins require deterministic columns.
--
-- Changelog mode must be upsert. The previous statement
-- detroit-transit-enrich-vehicle-positions materialized this topic in retract
-- mode because the LEFT JOINs are regular joins. The Lightning Table is ACTIVE,
-- and its SQL preview fails: "Bad Request: This topic has an unsupported
-- changelog mode of retract. Only append, upsert changelog mode(s) are
-- currently supported." Topic Messages still show the rows. Lightning and
-- Tableflow will not query a retract topic. This statement name is new so
-- deploy does not 409-skip the completed retract statement. CREATE OR ALTER
-- evolves the same topic. Transit Live owns the running copy and the agent
-- that reads it.
--
-- Stop identity is not on the raw vehicle record. A trip_id join to scheduled
-- stop_times is the wrong key for this static GTFS extract (feed ended
-- 2026-07-03; live positions do not sit on those schedules). The equality key
-- below is route_id plus ROUND(lat/lon * 1000), the same cell index as
-- tools/dimensions/route_stop_cells.py. The cell value is the stop on that
-- route nearest the cell center. A raw stop_id, when the feed sends one,
-- still wins.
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
  `enriched_ts` TIMESTAMP_LTZ(3),
  PRIMARY KEY (`key`) NOT ENFORCED
) WITH (
  'changelog.mode' = 'upsert'
) AS
SELECT
  CAST(COALESCE(v.`vehicle_id`, v.`entity_id`, v.`key`) AS BYTES) AS `key`,
  v.`vehicle_id`,
  v.`trip_id`,
  v.`route_id`,
  COALESCE(r.`route_short_name`, c.`route_short_name`) AS `route_short_name`,
  COALESCE(r.`route_long_name`, c.`route_long_name`) AS `route_long_name`,
  COALESCE(r.`route_color`, c.`route_color`) AS `route_color`,
  COALESCE(v.`stop_id`, c.`stop_id`) AS `stop_id`,
  COALESCE(s.`stop_name`, c.`stop_name`) AS `stop_name`,
  COALESCE(s.`stop_lat`, c.`stop_lat`) AS `stop_lat`,
  COALESCE(s.`stop_lon`, c.`stop_lon`) AS `stop_lon`,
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
    TO_TIMESTAMP_LTZ(v.`feed_timestamp`, 0)
  ) AS `event_ts`,
  TO_TIMESTAMP_LTZ(v.`feed_timestamp`, 0) AS `enriched_ts`
FROM `detroit.transit.raw.vehicle_positions` AS v
LEFT JOIN `detroit.transit.dim.gtfs_routes` AS r
  ON v.`route_id` = r.`route_id`
LEFT JOIN `detroit_transit_dim_gtfs_route_stop_cell_typed` AS c
  ON c.`key` = CONCAT(
    v.`route_id`,
    '|',
    CAST(CAST(ROUND(v.`latitude` * 1000) AS BIGINT) AS STRING),
    '|',
    CAST(CAST(ROUND(v.`longitude` * 1000) AS BIGINT) AS STRING)
  )
LEFT JOIN `detroit.transit.dim.gtfs_stops` AS s
  ON v.`stop_id` = s.`stop_id`
WHERE v.`is_deleted` IS DISTINCT FROM TRUE;
