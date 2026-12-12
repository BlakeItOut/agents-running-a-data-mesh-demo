-- detroit-transit-enrich-vehicle-positions
-- Primary Flink SQL for Detroit Transit Live (competition submission paste).
-- Joins DDOT GTFS-RT vehicle positions with static GTFS routes + stops SCD.
--
-- Inputs:  detroit.transit.raw.vehicle_positions
--          detroit.transit.dim.gtfs_routes
--          detroit.transit.dim.gtfs_stops
-- Output:  detroit.transit.enriched.vehicle_positions
-- Pool:    detroit-transit-flink-pool (lfcp-mvx85ox) / catalog detroit-transit-mesh

INSERT INTO `detroit.transit.enriched.vehicle_positions` (
  `key`,
  `vehicle_id`,
  `trip_id`,
  `route_id`,
  `route_short_name`,
  `route_long_name`,
  `route_color`,
  `stop_id`,
  `stop_name`,
  `stop_lat`,
  `stop_lon`,
  `latitude`,
  `longitude`,
  `bearing`,
  `speed`,
  `current_status`,
  `agency_id`,
  `entity_id`,
  `feed_timestamp`,
  `ingest_ts`,
  `event_ts`,
  `enriched_ts`
)
SELECT
  COALESCE(v.`vehicle_id`, v.`entity_id`, v.`key`) AS `key`,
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
FROM (
  SELECT
    `key`,
    `vehicle_id`,
    `trip_id`,
    `route_id`,
    `stop_id`,
    `latitude`,
    `longitude`,
    `bearing`,
    `speed`,
    `current_status`,
    `agency_id`,
    `entity_id`,
    `feed_timestamp`,
    `ingest_ts`,
    `timestamp`,
    `is_deleted`,
    PROCTIME() AS `proc_time`
  FROM `detroit.transit.raw.vehicle_positions`
) AS v
LEFT JOIN `detroit.transit.dim.gtfs_routes`
  FOR SYSTEM_TIME AS OF v.`proc_time` AS r
  ON v.`route_id` = COALESCE(r.`route_id`, r.`key`)
LEFT JOIN `detroit.transit.dim.gtfs_stops`
  FOR SYSTEM_TIME AS OF v.`proc_time` AS s
  ON v.`stop_id` = COALESCE(s.`stop_id`, s.`key`)
WHERE v.`is_deleted` IS DISTINCT FROM TRUE;
