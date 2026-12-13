-- detroit-transit-service-alerts-typed-view
-- The live topic is inferred as key/val BYTES (the typed CREATE TABLE was a no-op
-- against that inference). Read poller JSON the same way as raw vehicle positions.
CREATE VIEW IF NOT EXISTS `detroit_transit_service_alerts_typed` AS
SELECT
  CAST(`key` AS STRING) AS `key`,
  JSON_VALUE(CAST(`val` AS STRING), '$.entity_id') AS `entity_id`,
  JSON_VALUE(CAST(`val` AS STRING), '$.header') AS `header`,
  JSON_VALUE(CAST(`val` AS STRING), '$.description') AS `description`,
  JSON_VALUE(CAST(`val` AS STRING), '$.cause') AS `cause`,
  JSON_VALUE(CAST(`val` AS STRING), '$.effect') AS `effect`,
  JSON_VALUE(CAST(`val` AS STRING), '$.ingest_ts') AS `ingest_ts`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.feed_timestamp') AS BIGINT) AS `feed_timestamp`,
  CAST(JSON_VALUE(CAST(`val` AS STRING), '$.is_deleted') AS BOOLEAN) AS `is_deleted`
FROM `detroit.transit.service_alerts`;
