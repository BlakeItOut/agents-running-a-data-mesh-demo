-- detroit-transit-insight-input-copy
-- Changelog copy. CAST(key AS STRING) is required because the materialized
-- table key is BYTES. That cast drops the source upsert key, so Flink keeps a
-- correction state. STATE_TTL bounds it. sql.state-ttl is also set by the
-- deploy script on INSERT statements.
INSERT INTO `detroit.transit.insight_input`
SELECT /*+ STATE_TTL('src' = '6 h') */
  CAST(`key` AS STRING) AS `key`,
  `vehicle_id`,
  `route_id`,
  `route_short_name`,
  `route_long_name`,
  `stop_id`,
  `speed`,
  COALESCE(`event_ts`, TO_TIMESTAMP_LTZ(`feed_timestamp`, 0)) AS `event_ts`
FROM `detroit.transit.enriched.vehicle_positions` AS src
WHERE `route_id` IS NOT NULL AND `route_id` <> '';
