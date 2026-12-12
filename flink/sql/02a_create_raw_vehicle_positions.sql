-- detroit-transit-raw-vehicle-positions-view
-- Existing Kafka topic is inferred as key/val BYTES. Do NOT DROP TABLE (deletes topic data).
-- Typed access via VIEW + JSON_VALUE over the inferred table.
-- Confluent rejects CREATE OR REPLACE when the view already exists; IF NOT EXISTS keeps it.
CREATE VIEW IF NOT EXISTS `detroit_transit_raw_vehicle_positions_typed` AS
SELECT
  CAST(`key` AS STRING) AS `key`,
  JSON_VALUE(CAST(`val` AS STRING), '$.entity_id') AS `entity_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.agency_id') AS `agency_id`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.is_deleted') AS BOOLEAN) AS `is_deleted`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.feed_timestamp') AS BIGINT) AS `feed_timestamp`,
  JSON_VALUE(CAST(`val` AS STRING), '$.ingest_ts') AS `ingest_ts`,
  JSON_VALUE(CAST(`val` AS STRING), '$.vehicle_id') AS `vehicle_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.trip_id') AS `trip_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.route_id') AS `route_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.stop_id') AS `stop_id`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.latitude') AS DOUBLE) AS `latitude`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.longitude') AS DOUBLE) AS `longitude`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.bearing') AS DOUBLE) AS `bearing`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.speed') AS DOUBLE) AS `speed`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.timestamp') AS BIGINT) AS `timestamp`,
  JSON_VALUE(CAST(`val` AS STRING), '$.current_status') AS `current_status`
FROM `detroit.transit.raw.vehicle_positions`;
