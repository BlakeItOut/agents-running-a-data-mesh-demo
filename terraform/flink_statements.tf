# Flink SQL statements for Detroit Transit Live enrichment (C4).
# SQL sources live under ../flink/sql/ — one statement per file.
# Finite DDL statements complete; the enrich INSERT is continuous (CFU burn = B1).

locals {
  flink_sql_dir = "${path.module}/../flink/sql"

  flink_ddl_statements = (
    var.enable_flink_statements && var.enable_flink_tf_statements
    ) ? {
    "detroit-transit-dim-gtfs-routes"            = "01a_create_dim_gtfs_routes.sql"
    "detroit-transit-dim-gtfs-stops"             = "01b_create_dim_gtfs_stops.sql"
    "detroit-transit-raw-vehicle-positions"      = "02a_create_raw_vehicle_positions.sql"
    "detroit-transit-enriched-vehicle-positions" = "02b_create_enriched_vehicle_positions.sql"
    "detroit-transit-service-alerts-table"       = "02c_create_service_alerts.sql"
  } : {}
}

resource "confluent_flink_statement" "ddl" {
  for_each = local.flink_ddl_statements

  statement_name = each.key
  # Strip leading comment lines so the provider receives executable SQL only.
  statement = join(
    "\n",
    [
      for line in split("\n", file("${local.flink_sql_dir}/${each.value}")) :
      line if trimspace(line) != "" && !startswith(trimspace(line), "--")
    ]
  )

  properties = {
    "sql.current-catalog"  = confluent_environment.detroit_transit.display_name
    "sql.current-database" = confluent_kafka_cluster.detroit_transit.display_name
  }

  rest_endpoint = data.confluent_flink_region.main.rest_endpoint

  organization {
    id = data.confluent_organization.main.id
  }
  environment {
    id = confluent_environment.detroit_transit.id
  }
  compute_pool {
    id = confluent_flink_compute_pool.detroit_transit.id
  }
  principal {
    id = confluent_service_account.flink_statements_runner[0].id
  }
  credentials {
    key    = confluent_api_key.flink_statement_manager[0].id
    secret = confluent_api_key.flink_statement_manager[0].secret
  }

  depends_on = [
    confluent_kafka_topic.detroit_transit,
    confluent_kafka_topic.detroit_dims,
    confluent_role_binding.flink_statements_runner_env_admin,
    confluent_role_binding.flink_statement_manager_assigner,
    confluent_api_key.flink_statement_manager,
  ]

  lifecycle {
    prevent_destroy = false
  }
}

resource "confluent_flink_statement" "enrich_vehicle_positions" {
  count = var.enable_flink_statements && var.enable_flink_tf_statements ? 1 : 0

  statement_name = "detroit-transit-enrich-vehicle-positions"
  statement = join(
    "\n",
    [
      for line in split("\n", file("${local.flink_sql_dir}/03_enrich_vehicle_positions.sql")) :
      line if trimspace(line) != "" && !startswith(trimspace(line), "--")
    ]
  )

  properties = {
    "sql.current-catalog"  = confluent_environment.detroit_transit.display_name
    "sql.current-database" = confluent_kafka_cluster.detroit_transit.display_name
  }

  rest_endpoint = data.confluent_flink_region.main.rest_endpoint

  organization {
    id = data.confluent_organization.main.id
  }
  environment {
    id = confluent_environment.detroit_transit.id
  }
  compute_pool {
    id = confluent_flink_compute_pool.detroit_transit.id
  }
  principal {
    id = confluent_service_account.flink_statements_runner[0].id
  }
  credentials {
    key    = confluent_api_key.flink_statement_manager[0].id
    secret = confluent_api_key.flink_statement_manager[0].secret
  }

  depends_on = [
    confluent_flink_statement.ddl,
  ]

  lifecycle {
    prevent_destroy = false
  }
}
