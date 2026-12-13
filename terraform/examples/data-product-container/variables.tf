variable "confluent_cloud_api_key" {
  description = "Confluent Cloud API key. Required for plan. Not a default."
  type        = string
  sensitive   = true
}

variable "confluent_cloud_api_secret" {
  description = "Confluent Cloud API secret. Required for plan. Not a default."
  type        = string
  sensitive   = true
}

variable "environment_id" {
  type    = string
  default = "env-n9y8kv"
}

variable "kafka_cluster_id" {
  type    = string
  default = "lkc-81owqp7"
}

variable "kafka_rest_endpoint" {
  description = "Kafka REST endpoint. Plan does not apply. Supply the live value from terraform output when planning against the account."
  type        = string
}

variable "kafka_api_key" {
  type      = string
  sensitive = true
}

variable "kafka_api_secret" {
  type      = string
  sensitive = true
}

variable "schema_registry_id" {
  type = string
}

variable "schema_registry_rest_endpoint" {
  type = string
}

variable "schema_registry_api_key" {
  type      = string
  sensitive = true
}

variable "schema_registry_api_secret" {
  type      = string
  sensitive = true
}
