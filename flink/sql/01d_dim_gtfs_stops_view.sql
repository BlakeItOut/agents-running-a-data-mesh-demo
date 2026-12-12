-- detroit-transit-dim-gtfs-stops-view
-- Dim topic is inferred as key/val BYTES (plain JSON from publish_gtfs_dims).
-- Do NOT DROP TABLE (deletes Kafka topic). Typed access via VIEW + JSON_VALUE.
CREATE VIEW IF NOT EXISTS `detroit_transit_dim_gtfs_stops_typed` AS
SELECT
  CAST(`key` AS STRING) AS `key`,
  COALESCE(
    JSON_VALUE(CAST(`val` AS STRING), '$.stop_id'),
    CAST(`key` AS STRING)
  ) AS `stop_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.stop_code') AS `stop_code`,
  JSON_VALUE(CAST(`val` AS STRING), '$.stop_name') AS `stop_name`,
  JSON_VALUE(CAST(`val` AS STRING), '$.stop_desc') AS `stop_desc`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.stop_lat') AS DOUBLE) AS `stop_lat`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.stop_lon') AS DOUBLE) AS `stop_lon`,
  JSON_VALUE(CAST(`val` AS STRING), '$.location_type') AS `location_type`,
  JSON_VALUE(CAST(`val` AS STRING), '$.parent_station') AS `parent_station`,
  JSON_VALUE(CAST(`val` AS STRING), '$.wheelchair_boarding') AS `wheelchair_boarding`
FROM `detroit.transit.dim.gtfs_stops`;
