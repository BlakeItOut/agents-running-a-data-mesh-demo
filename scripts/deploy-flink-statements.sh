#!/usr/bin/env bash
# Deploy Flink SQL files under flink/sql/ via Confluent CLI (manual / recovery path).
# Preferred path: terraform apply with enable_flink_statements=true (see terraform/).
# This script is the runbook fallback when Terraform statement apply is blocked.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SQL_DIR="${ROOT}/flink/sql"
POOL_ID="${FLINK_COMPUTE_POOL_ID:-lfcp-mvx85ox}"
ENV_ID="${FLINK_ENV_ID:-${KAFKA_ENV_ID:-env-n9y8kv}}"
CATALOG="${FLINK_CATALOG_NAME:-detroit-transit-mesh}"
DATABASE="${FLINK_DATABASE_NAME:-detroit-transit-cluster}"

ORDER=(
  01a_create_dim_gtfs_routes.sql
  01b_create_dim_gtfs_stops.sql
  01c_dim_gtfs_routes_view.sql
  01d_dim_gtfs_stops_view.sql
  02a_create_raw_vehicle_positions.sql
  02b_create_enriched_vehicle_positions.sql
  02c_create_service_alerts.sql
  03_enrich_vehicle_positions.sql
)

if ! command -v confluent >/dev/null 2>&1; then
  echo "ERROR: confluent CLI not on PATH" >&2
  exit 1
fi

strip_sql_comments() {
  # Drop full-line -- comments; keep executable SQL.
  awk 'match($0,/^[[:space:]]*--/){next} {print}' "$1"
}

echo "Using env=${ENV_ID} pool=${POOL_ID} catalog=${CATALOG} database=${DATABASE}"
confluent environment use "${ENV_ID}" >/dev/null

for name in "${ORDER[@]}"; do
  path="${SQL_DIR}/${name}"
  if [[ ! -f "${path}" ]]; then
    echo "SKIP missing ${name}"
    continue
  fi
  stmt_name="$(basename "${name}" .sql | tr '_' '-')"
  # Prefer the detroit-transit-* prefix from the first comment when present.
  if head -1 "${path}" | grep -q '^-- detroit-transit'; then
    stmt_name="$(head -1 "${path}" | sed 's/^--[[:space:]]*//')"
  fi
  tmp="$(mktemp)"
  strip_sql_comments "${path}" >"${tmp}"
  if [[ ! -s "${tmp}" ]]; then
    echo "SKIP empty SQL after comment strip: ${name}"
    rm -f "${tmp}"
    continue
  fi
  echo "=== Creating statement ${stmt_name} from ${name} ==="
  # --wait is finite for DDL; continuous INSERT returns once accepted.
  confluent flink statement create "${stmt_name}" \
    --compute-pool "${POOL_ID}" \
    --database "${DATABASE}" \
    --sql "$(cat "${tmp}")" \
    || echo "WARN: create failed for ${stmt_name} (may already exist)"
  rm -f "${tmp}"
done

echo "Done. List with: confluent flink statement list --compute-pool ${POOL_ID}"
