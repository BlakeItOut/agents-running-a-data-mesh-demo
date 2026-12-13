-- detroit-transit-live-insights
-- One model call per route per closed 1-minute window, not per GPS point.
-- A window closes after a later event_ts advances the watermark (60s delay).
INSERT INTO `detroit.transit.insights`
SELECT
  CONCAT(w.route_id, '|', CAST(w.window_start AS STRING)) AS `key`,
  COALESCE(JSON_VALUE(a.response, '$.kind'), w.signal) AS `kind`,
  w.route_id,
  w.route_short_name,
  w.route_long_name,
  CAST(w.window_start AS STRING) AS `window_start`,
  CAST(w.window_end AS STRING) AS `window_end`,
  w.vehicle_count,
  w.stop_count,
  w.avg_speed_mps,
  w.signal,
  CAST(NULL AS STRING) AS `alert_header`,
  a.status AS `agent_status`,
  COALESCE(JSON_VALUE(a.response, '$.summary'), a.response) AS `summary`,
  a.response AS `response`
FROM (
  SELECT
    `route_id`,
    MAX(`route_short_name`) AS `route_short_name`,
    MAX(`route_long_name`) AS `route_long_name`,
    `window_start`,
    `window_end`,
    COUNT(DISTINCT `vehicle_id`) AS `vehicle_count`,
    COUNT(DISTINCT `stop_id`) AS `stop_count`,
    AVG(`speed`) AS `avg_speed_mps`,
    CASE
      WHEN COUNT(DISTINCT `vehicle_id`) >= 3
           AND COUNT(DISTINCT `stop_id`) >= 1
           AND COUNT(DISTINCT `stop_id`) < COUNT(DISTINCT `vehicle_id`)
        THEN 'bunching'
      WHEN COUNT(DISTINCT `vehicle_id`) <= 1
        THEN 'headway_gap'
      ELSE 'steady'
    END AS `signal`
  FROM TABLE(
    TUMBLE(
      TABLE `detroit.transit.insight_input`,
      DESCRIPTOR(`event_ts`),
      INTERVAL '1' MINUTE
    )
  )
  GROUP BY `route_id`, `window_start`, `window_end`
) AS w,
LATERAL TABLE(
  AI_RUN_AGENT(
    'detroit_transit_live_agent',
    CONCAT(
      '{"source":"vehicle_window","route_id":"', REPLACE(COALESCE(w.route_id, ''), '"', ''),
      '","route_short_name":"', REPLACE(COALESCE(w.route_short_name, ''), '"', ''),
      '","route_long_name":"', REPLACE(COALESCE(w.route_long_name, ''), '"', ''),
      '","vehicle_count":', CAST(w.vehicle_count AS STRING),
      ',"stop_count":', CAST(w.stop_count AS STRING),
      ',"avg_speed_mps":', CAST(COALESCE(w.avg_speed_mps, CAST(0 AS DOUBLE)) AS STRING),
      ',"signal":"', w.signal,
      '","alert_header":""}'
    ),
    CONCAT(w.route_id, '|', CAST(w.window_start AS STRING))
  )
) AS a(status, response);
