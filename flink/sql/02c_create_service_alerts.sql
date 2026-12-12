-- detroit-transit-service-alerts-table
CREATE TABLE IF NOT EXISTS `detroit.transit.service_alerts` (
  `entity_id` STRING,
  `agency_id` STRING,
  `is_deleted` BOOLEAN,
  `feed_timestamp` BIGINT,
  `ingest_ts` STRING,
  `cause` STRING,
  `effect` STRING,
  `header` STRING,
  `description` STRING,
  `topic` STRING,
  `feed` STRING,
  `key` STRING
) WITH (
  'value.format' = 'json-registry',
  'key.format' = 'raw'
);
