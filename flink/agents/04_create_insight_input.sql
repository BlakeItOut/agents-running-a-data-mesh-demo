-- detroit-transit-insight-input-table
-- Upsert of the latest enriched position per vehicle, with an event-time watermark
-- so route windows can close. key is the enriched vehicle key cast to STRING.
CREATE TABLE IF NOT EXISTS `detroit.transit.insight_input` (
  `key` STRING,
  `vehicle_id` STRING,
  `route_id` STRING,
  `route_short_name` STRING,
  `route_long_name` STRING,
  `stop_id` STRING,
  `speed` DOUBLE,
  `event_ts` TIMESTAMP_LTZ(3),
  WATERMARK FOR `event_ts` AS `event_ts` - INTERVAL '60' SECOND,
  PRIMARY KEY (`key`) NOT ENFORCED
) DISTRIBUTED BY HASH(`key`) INTO 6 BUCKETS
WITH (
  'value.format' = 'json-registry',
  'key.format' = 'raw'
);
