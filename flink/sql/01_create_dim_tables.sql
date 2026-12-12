-- Detroit Transit Live — static GTFS dimension tables (SCD / upsert)
-- Catalog: detroit-transit-mesh  Database: detroit-transit-cluster
-- Kafka topics (Terraform): detroit.transit.dim.gtfs_routes, detroit.transit.dim.gtfs_stops
--
-- Bind Flink tables to the compacted topics declared in terraform/topics.tf.
-- Skip these statements if the tables already exist in the catalog.
-- Confluent Flink: raw key format requires the key column to be named `key`.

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
