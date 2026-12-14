-- detroit-transit-route-stop-cell-projection
-- Compacted JSON from tools/dimensions/publish_route_stop_cells.py.
-- Key is route_id|lat_cell|lon_cell. Do not DROP TABLE (that deletes the topic).
CREATE VIEW `detroit_transit_dim_gtfs_route_stop_cell_typed` AS
SELECT
  CAST(`key` AS STRING) AS `key`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_id') AS `route_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.stop_id') AS `stop_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.stop_name') AS `stop_name`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.stop_lat') AS DOUBLE) AS `stop_lat`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.stop_lon') AS DOUBLE) AS `stop_lon`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_short_name') AS `route_short_name`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_long_name') AS `route_long_name`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_color') AS `route_color`
FROM `detroit.transit.dim.gtfs_route_stop_cell`;
