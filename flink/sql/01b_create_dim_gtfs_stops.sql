-- detroit-transit-dim-gtfs-stops
-- Kafka key is raw stop_id; Confluent Flink requires the raw key column be named `key`.
CREATE TABLE IF NOT EXISTS `detroit.transit.dim.gtfs_stops` (
  `key` STRING NOT NULL,
  `stop_id` STRING,
  `stop_code` STRING,
  `stop_name` STRING,
  `stop_desc` STRING,
  `stop_lat` DOUBLE,
  `stop_lon` DOUBLE,
  `location_type` STRING,
  `parent_station` STRING,
  `wheelchair_boarding` STRING,
  PRIMARY KEY (`key`) NOT ENFORCED
) WITH (
  'changelog.mode' = 'upsert',
  'key.format' = 'raw',
  'value.format' = 'json-registry',
  'value.fields-include' = 'ALL'
);
