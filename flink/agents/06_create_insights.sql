-- detroit-transit-insights-table
CREATE TABLE IF NOT EXISTS `detroit.transit.insights` (
  `key` STRING,
  `kind` STRING,
  `route_id` STRING,
  `route_short_name` STRING,
  `route_long_name` STRING,
  `window_start` STRING,
  `window_end` STRING,
  `vehicle_count` BIGINT,
  `stop_count` BIGINT,
  `avg_speed_mps` DOUBLE,
  `signal` STRING,
  `alert_header` STRING,
  `agent_status` STRING,
  `summary` STRING,
  `response` STRING,
  PRIMARY KEY (`key`) NOT ENFORCED
) DISTRIBUTED BY HASH(`key`) INTO 6 BUCKETS
WITH (
  'value.format' = 'json-registry',
  'key.format' = 'raw'
);
