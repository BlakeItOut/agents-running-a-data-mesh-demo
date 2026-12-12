-- detroit-transit-dim-gtfs-routes
-- Kafka key is raw route_id; Confluent Flink requires the raw key column be named `key`.
CREATE TABLE IF NOT EXISTS `detroit.transit.dim.gtfs_routes` (
  `key` STRING NOT NULL,
  `route_id` STRING,
  `agency_id` STRING,
  `route_short_name` STRING,
  `route_long_name` STRING,
  `route_desc` STRING,
  `route_type` INT,
  `route_url` STRING,
  `route_color` STRING,
  `route_text_color` STRING,
  PRIMARY KEY (`key`) NOT ENFORCED
) WITH (
  'changelog.mode' = 'upsert',
  'key.format' = 'raw',
  'value.format' = 'json-registry',
  'value.fields-include' = 'ALL'
);
