-- detroit-transit-dim-gtfs-routes-view
-- Dim topic is inferred as key/val BYTES (plain JSON from publish_gtfs_dims).
-- Do NOT DROP TABLE (deletes Kafka topic). Typed access via VIEW + JSON_VALUE.
CREATE VIEW IF NOT EXISTS `detroit_transit_dim_gtfs_routes_typed` AS
SELECT
  CAST(`key` AS STRING) AS `key`,
  COALESCE(
    JSON_VALUE(CAST(`val` AS STRING), '$.route_id'),
    CAST(`key` AS STRING)
  ) AS `route_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.agency_id') AS `agency_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_short_name') AS `route_short_name`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_long_name') AS `route_long_name`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_desc') AS `route_desc`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.route_type') AS INT) AS `route_type`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_url') AS `route_url`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_color') AS `route_color`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_text_color') AS `route_text_color`
FROM `detroit.transit.dim.gtfs_routes`;
