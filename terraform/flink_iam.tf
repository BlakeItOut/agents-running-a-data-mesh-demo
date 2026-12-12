# Flink statement principals + API key (extends PR #33 pool with runnable SQL).
# Pattern follows Confluent flink-quickstart: statements-runner principal +
# FlinkDeveloper app-manager that submits statements as the runner.

data "confluent_organization" "main" {}

data "confluent_flink_region" "main" {
  cloud  = var.cloud_provider
  region = var.region
}

resource "confluent_service_account" "flink_statements_runner" {
  count = var.enable_flink_statements ? 1 : 0

  display_name = "${var.cluster_name}-flink-statements-runner"
  description  = "Runs Detroit Transit Flink SQL statements (enrichment joins)"
}

resource "confluent_service_account" "flink_statement_manager" {
  count = var.enable_flink_statements ? 1 : 0

  display_name = "${var.cluster_name}-flink-statement-manager"
  description  = "Submits Flink statements and holds the Flink API key"
}

resource "confluent_role_binding" "flink_statements_runner_env_admin" {
  count = var.enable_flink_statements ? 1 : 0

  principal   = "User:${confluent_service_account.flink_statements_runner[0].id}"
  role_name   = "EnvironmentAdmin"
  crn_pattern = confluent_environment.detroit_transit.resource_name
}

resource "confluent_role_binding" "flink_statement_manager_developer" {
  count = var.enable_flink_statements ? 1 : 0

  principal   = "User:${confluent_service_account.flink_statement_manager[0].id}"
  role_name   = "FlinkDeveloper"
  crn_pattern = confluent_environment.detroit_transit.resource_name
}

resource "confluent_role_binding" "flink_statement_manager_assigner" {
  count = var.enable_flink_statements ? 1 : 0

  principal   = "User:${confluent_service_account.flink_statement_manager[0].id}"
  role_name   = "Assigner"
  crn_pattern = "${data.confluent_organization.main.resource_name}/service-account=${confluent_service_account.flink_statements_runner[0].id}"
}

resource "confluent_api_key" "flink_statement_manager" {
  count = var.enable_flink_statements ? 1 : 0

  display_name = "${var.cluster_name}-flink-api-key"
  description  = "Flink API Key for Detroit transit statement manager"

  owner {
    id          = confluent_service_account.flink_statement_manager[0].id
    api_version = confluent_service_account.flink_statement_manager[0].api_version
    kind        = confluent_service_account.flink_statement_manager[0].kind
  }

  managed_resource {
    id          = data.confluent_flink_region.main.id
    api_version = data.confluent_flink_region.main.api_version
    kind        = data.confluent_flink_region.main.kind

    environment {
      id = confluent_environment.detroit_transit.id
    }
  }

  depends_on = [
    confluent_role_binding.flink_statement_manager_developer,
    confluent_role_binding.flink_statement_manager_assigner,
    confluent_role_binding.flink_statements_runner_env_admin,
    confluent_flink_compute_pool.detroit_transit,
  ]

  lifecycle {
    prevent_destroy = false
  }
}
