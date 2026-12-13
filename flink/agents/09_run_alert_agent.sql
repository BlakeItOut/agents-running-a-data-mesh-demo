-- detroit-transit-live-alert-insights
-- One model call per service-alert row that has a header.
-- Separate from the vehicle window so an empty alert topic cannot hold its watermark.
INSERT INTO `detroit.transit.insights`
SELECT /*+ STATE_TTL('s' = '6 h') */
  CONCAT('alert|', s.`key`) AS `key`,
  COALESCE(JSON_VALUE(a.response, '$.kind'), 'service_summary') AS `kind`,
  CAST(NULL AS STRING) AS `route_id`,
  CAST(NULL AS STRING) AS `route_short_name`,
  CAST(NULL AS STRING) AS `route_long_name`,
  COALESCE(s.`ingest_ts`, CAST(s.`feed_timestamp` AS STRING)) AS `window_start`,
  CAST(NULL AS STRING) AS `window_end`,
  CAST(NULL AS BIGINT) AS `vehicle_count`,
  CAST(NULL AS BIGINT) AS `stop_count`,
  CAST(NULL AS DOUBLE) AS `avg_speed_mps`,
  'service_summary' AS `signal`,
  s.`header` AS `alert_header`,
  a.status AS `agent_status`,
  COALESCE(JSON_VALUE(a.response, '$.summary'), a.response) AS `summary`,
  a.response AS `response`
FROM `detroit_transit_service_alerts_typed` AS s,
LATERAL TABLE(
  AI_RUN_AGENT(
    'detroit_transit_live_agent',
    CONCAT(
      '{"source":"service_alert","alert_header":"', REPLACE(COALESCE(s.`header`, ''), '"', ''),
      '","alert_description":"', REPLACE(COALESCE(s.`description`, ''), '"', ''),
      '","cause":"', REPLACE(COALESCE(s.`cause`, ''), '"', ''),
      '","effect":"', REPLACE(COALESCE(s.`effect`, ''), '"', ''),
      '","signal":"service_summary"}'
    ),
    CONCAT('alert|', s.`key`)
  )
) AS a(status, response)
WHERE s.`is_deleted` IS NOT TRUE
  AND s.`header` IS NOT NULL
  AND s.`header` <> '';
