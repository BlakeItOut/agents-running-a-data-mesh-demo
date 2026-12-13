-- Take only new Kafka records. Turn upserts into append events before evaluating
-- rules; tombstones and before-images describe a deletion, not an invalid state.
vehicle_source AS (
  SELECT CAST(`key` AS STRING) AS source_key, `$rowtime` AS published_at,
         vehicle_id, latitude, longitude, speed, bearing, event_ts,
         stop_id, stop_name, stop_lat, stop_lon
  FROM `detroit.transit.enriched.vehicle_positions`
       /*+ OPTIONS('scan.startup.mode' = 'latest-offset') */
),
vehicles AS (
  SELECT * FROM TO_CHANGELOG(
    input => TABLE vehicle_source,
    op_mapping => MAP['INSERT, UPDATE_AFTER', 'record'],
    produces_full_deletes => FALSE
  )
),
insight_source AS (
  SELECT CAST(`key` AS STRING) AS source_key, `$rowtime` AS published_at,
         kind, signal, route_id, window_start, window_end, vehicle_count,
         stop_count, avg_speed_mps, alert_header, agent_status, summary
  FROM `detroit.transit.insights`
       /*+ OPTIONS('scan.startup.mode' = 'latest-offset') */
),
insights AS (
  SELECT * FROM TO_CHANGELOG(
    input => TABLE insight_source,
    op_mapping => MAP['INSERT, UPDATE_AFTER', 'record'],
    produces_full_deletes => FALSE
  )
)
