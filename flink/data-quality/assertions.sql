, vehicle_checks AS (
  SELECT source_key, published_at, event_ts,
    'detroit.transit.enriched.vehicle_positions' AS topic_name,
    ARRAY[
      CASE WHEN NULLIF(TRIM(vehicle_id), '') IS NULL THEN 'vehicle.id.required' END,
      CASE WHEN latitude IS NULL OR longitude IS NULL THEN 'vehicle.position.required' END,
      CASE WHEN event_ts IS NULL THEN 'vehicle.event_time.required' END,
      CASE WHEN event_ts IS NOT NULL AND (
        published_at < event_ts - INTERVAL '30' SECOND
        OR published_at > event_ts + INTERVAL '5' MINUTE
      ) THEN 'vehicle.event_time.freshness' END,
      CASE WHEN latitude NOT BETWEEN 42.20 AND 42.52
             OR longitude NOT BETWEEN -83.35 AND -82.88 THEN 'vehicle.position.detroit_bounds' END,
      CASE WHEN speed NOT BETWEEN 0.0 AND 35.0 THEN 'vehicle.speed.range' END,
      CASE WHEN bearing < 0.0 OR bearing >= 360.0 THEN 'vehicle.bearing.range' END,
      CASE WHEN (stop_id IS NOT NULL OR stop_name IS NOT NULL OR stop_lat IS NOT NULL OR stop_lon IS NOT NULL)
            AND (NULLIF(TRIM(stop_id), '') IS NULL OR NULLIF(TRIM(stop_name), '') IS NULL
                 OR stop_lat IS NULL OR stop_lon IS NULL) THEN 'vehicle.stop.complete' END,
      CASE WHEN stop_lat NOT BETWEEN 42.20 AND 42.52
             OR stop_lon NOT BETWEEN -83.35 AND -82.88 THEN 'vehicle.stop.detroit_bounds' END
    ] AS rule_ids
  FROM vehicles
),
insight_times AS (
  SELECT *,
    CASE WHEN REGEXP_EXTRACT(window_start, '^([0-9]{10})$', 1) IS NOT NULL
      THEN TO_TIMESTAMP_LTZ(TRY_CAST(window_start AS BIGINT), 0)
      ELSE TRY_CAST(REGEXP_REPLACE(REPLACE(window_start, 'T', ' '), 'Z$', '') AS TIMESTAMP_LTZ(3))
    END AS start_at,
    TRY_CAST(window_end AS TIMESTAMP_LTZ(3)) AS end_at,
    COALESCE(source_key LIKE 'alert|%', FALSE) AS is_alert
  FROM insights
),
insight_clock AS (
  SELECT *, CASE WHEN is_alert THEN start_at ELSE end_at END AS event_ts
  FROM insight_times
),
insight_checks AS (
  SELECT source_key, published_at, event_ts, 'detroit.transit.insights' AS topic_name,
    ARRAY[
      CASE WHEN NULLIF(TRIM(source_key), '') IS NULL OR NULLIF(TRIM(kind), '') IS NULL
             OR NULLIF(TRIM(signal), '') IS NULL OR NULLIF(TRIM(agent_status), '') IS NULL
             OR (agent_status = 'SUCCESS' AND NULLIF(TRIM(summary), '') IS NULL)
        THEN 'insight.core.required' END,
      CASE WHEN is_alert AND NULLIF(TRIM(alert_header), '') IS NULL THEN 'insight.alert.header.required' END,
      CASE WHEN NOT is_alert AND (NULLIF(TRIM(route_id), '') IS NULL
             OR vehicle_count IS NULL OR stop_count IS NULL) THEN 'insight.route.fields.required' END,
      CASE WHEN start_at IS NULL OR event_ts IS NULL THEN 'insight.event_time.required' END,
      CASE WHEN NOT is_alert AND end_at <= start_at THEN 'insight.window.order' END,
      CASE WHEN NOT is_alert AND (vehicle_count < 1 OR stop_count < 0)
        THEN 'insight.route.counts.range' END,
      CASE WHEN NOT is_alert AND avg_speed_mps NOT BETWEEN 0.0 AND 35.0 THEN 'insight.route.speed.range' END,
      CASE WHEN event_ts IS NOT NULL AND (
        published_at < event_ts - INTERVAL '30' SECOND
        OR published_at > event_ts + INTERVAL '10' MINUTE
      ) THEN 'insight.event_time.freshness' END
    ] AS rule_ids
  FROM insight_clock
),
checks AS (
  SELECT * FROM vehicle_checks UNION ALL SELECT * FROM insight_checks
),
violations AS (
  SELECT source_key, published_at, event_ts, topic_name, rule_id,
    CASE WHEN rule_id LIKE '%.freshness' THEN 'dataquality.topic.freshness_breached'
         ELSE 'dataquality.contract.validation_failed' END AS event_type,
    SHA2(JSON_ARRAY(topic_name, source_key, CAST(published_at AS STRING), rule_id), 256) AS event_id
  FROM checks CROSS JOIN UNNEST(rule_ids) AS rules(rule_id)
  WHERE rule_id IS NOT NULL
)
SELECT CAST(event_id AS BYTES) AS `key`,
  CAST(JSON_OBJECT(
    'event_id' VALUE event_id,
    'type' VALUE event_type,
    'family' VALUE 'dataquality',
    'occurred_at' VALUE CONCAT(REPLACE(CAST(published_at AS STRING), ' ', 'T'), 'Z'),
    'repo' VALUE 'BlakeItOut/agents-running-a-data-mesh-demo',
    'actor' VALUE 'detroit-transit-data-quality',
    'source' VALUE 'flink.data-quality',
    'topic' VALUE 'detroit.transit.ops.events',
    'payload' VALUE JSON_OBJECT(
      'topic_name' VALUE topic_name,
      'rule_id' VALUE rule_id,
      'record_key' VALUE source_key,
      'message_timestamp' VALUE CONCAT(REPLACE(CAST(published_at AS STRING), ' ', 'T'), 'Z'),
      'event_timestamp' VALUE CONCAT(REPLACE(CAST(event_ts AS STRING), ' ', 'T'), 'Z'),
      'verdict' VALUE 'fail',
      'gardener' VALUE CASE WHEN rule_id LIKE '%.freshness' THEN 'feed' ELSE 'contract' END,
      'freshness' VALUE CASE WHEN rule_id LIKE '%.freshness' AND published_at > event_ts
                             THEN 'stale' ELSE 'unknown' END,
      'reason' VALUE CASE WHEN rule_id NOT LIKE '%.freshness' THEN rule_id
                          WHEN published_at < event_ts THEN 'event_timestamp_in_future'
                          ELSE 'event_timestamp_too_old' END,
      'delivery' VALUE 'push'
    )
  ) AS BYTES) AS val
FROM violations
