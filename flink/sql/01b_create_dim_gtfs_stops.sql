-- detroit-transit-dim-gtfs-stops
CREATE TABLE IF NOT EXISTS `detroit.transit.dim.gtfs_stops` (
  `stop_id` STRING NOT NULL,
  `stop_code` STRING,
  `stop_name` STRING,
  `stop_desc` STRING,
  `stop_lat` DOUBLE,
  `stop_lon` DOUBLE,
  `location_type` STRING,
  `parent_station` STRING,
  `wheelchair_boarding` STRING,
  PRIMARY KEY (`stop_id`) NOT ENFORCED
) WITH (
  'changelog.mode' = 'upsert',
  'key.format' = 'raw',
  'value.format' = 'json-registry',
  'value.fields-include' = 'ALL'
);
