-- UTC clock and synthetic records; SELECT-only, no production topic writes.
vehicles AS (
  SELECT source_key, TO_TIMESTAMP_LTZ(1797174300000, 3) AS published_at,
         vehicle_id, latitude, longitude, speed, bearing,
         TO_TIMESTAMP_LTZ(event_ms, 3) AS event_ts,
         stop_id, stop_name, stop_lat, stop_lon
  FROM (VALUES
    ('vehicle-healthy', 'v1', 42.20, -83.35, 35.0, 359.9, 1797174000000,
      's1', 'A stop', 42.52, -82.88),
    ('vehicle-off-route', CAST(NULL AS STRING), 0.0, 0.0, -1.0, 360.0, 1797173999999,
      's2', CAST(NULL AS STRING), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE)),
    ('vehicle-missing', 'v3', CAST(NULL AS DOUBLE), 0.0, CAST(NULL AS DOUBLE),
      CAST(NULL AS DOUBLE), CAST(NULL AS BIGINT), CAST(NULL AS STRING),
      CAST(NULL AS STRING), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE)),
    ('vehicle-stop-optional', 'v4', 42.33, -83.05, CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE),
      1797174330000, CAST(NULL AS STRING), CAST(NULL AS STRING), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE))
  ) AS t(source_key, vehicle_id, latitude, longitude, speed, bearing,
         event_ms, stop_id, stop_name, stop_lat, stop_lon)
),
insights AS (
  SELECT source_key, TO_TIMESTAMP_LTZ(1797174300000, 3) AS published_at,
         kind, signal, route_id, window_start, window_end, vehicle_count,
         stop_count, avg_speed_mps, alert_header, agent_status, summary
  FROM (VALUES
    ('route-healthy', 'steady', 'steady', '39', '2026-12-13 14:54:00.000',
      '2026-12-13 14:55:00.000', 1, 2, 0.0, CAST(NULL AS STRING), 'SUCCESS', 'Running normally'),
    ('route-bad', 'steady', 'steady', CAST(NULL AS STRING), '2026-12-13 14:17:00.000',
      '2026-12-13 14:16:00.000', 1, -1, 36.0, CAST(NULL AS STRING), 'SUCCESS', CAST(NULL AS STRING)),
    ('alert|healthy-iso', 'service_summary', 'service_summary', CAST(NULL AS STRING),
      '2026-12-13T15:04:59.123456Z', CAST(NULL AS STRING), CAST(NULL AS BIGINT),
      CAST(NULL AS BIGINT), CAST(NULL AS DOUBLE), 'Detour', 'SUCCESS', 'Detour'),
    ('alert|healthy-epoch', 'service_summary', 'service_summary', CAST(NULL AS STRING),
      '1797174300', CAST(NULL AS STRING), CAST(NULL AS BIGINT), CAST(NULL AS BIGINT),
      CAST(NULL AS DOUBLE), 'Detour', 'SUCCESS', 'Detour'),
    ('alert|bad', 'service_summary', 'service_summary', CAST(NULL AS STRING),
      'not a timestamp', CAST(NULL AS STRING), CAST(NULL AS BIGINT), CAST(NULL AS BIGINT),
      CAST(NULL AS DOUBLE), CAST(NULL AS STRING), 'SUCCESS', 'Summary')
  ) AS t(source_key, kind, signal, route_id, window_start, window_end, vehicle_count,
         stop_count, avg_speed_mps, alert_header, agent_status, summary)
)
