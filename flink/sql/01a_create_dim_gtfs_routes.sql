-- detroit-transit-dim-gtfs-routes
CREATE TABLE IF NOT EXISTS `detroit.transit.dim.gtfs_routes` (
  `route_id` STRING NOT NULL,
  `agency_id` STRING,
  `route_short_name` STRING,
  `route_long_name` STRING,
  `route_desc` STRING,
  `route_type` INT,
  `route_url` STRING,
  `route_color` STRING,
  `route_text_color` STRING,
  PRIMARY KEY (`route_id`) NOT ENFORCED
) WITH (
  'changelog.mode' = 'upsert',
  'key.format' = 'raw',
  'value.format' = 'json-registry',
  'value.fields-include' = 'ALL'
);
