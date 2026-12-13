variable "product_key" {
  description = "Short product key used in tag and business-metadata names. Letters, digits, underscore."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z][A-Za-z0-9_]*$", var.product_key))
    error_message = "product_key must start with a letter and contain only letters, digits, and underscores."
  }
}

variable "environment_id" {
  description = "Confluent Cloud environment id (env-...)."
  type        = string
}

variable "kafka_cluster_id" {
  description = "Kafka cluster id (lkc-...)."
  type        = string
}

variable "kafka_rest_endpoint" {
  description = "Kafka REST endpoint for topic management."
  type        = string
}

variable "kafka_api_key" {
  description = "Kafka API key used to manage topics (CloudClusterAdmin or equivalent)."
  type        = string
  sensitive   = true
}

variable "kafka_api_secret" {
  description = "Kafka API secret used to manage topics."
  type        = string
  sensitive   = true
}

variable "schema_registry_id" {
  description = "Schema Registry cluster id (lsrc-...)."
  type        = string
}

variable "schema_registry_rest_endpoint" {
  description = "Schema Registry REST endpoint."
  type        = string
}

variable "schema_registry_api_key" {
  description = "Schema Registry API key."
  type        = string
  sensitive   = true
}

variable "schema_registry_api_secret" {
  description = "Schema Registry API secret."
  type        = string
  sensitive   = true
}

variable "cloud" {
  description = "Cloud provider for Lightning Tables (AWS, GCP, or AZURE)."
  type        = string
  default     = "AWS"
}

variable "region" {
  description = "Region for Lightning Tables. Must match the Kafka cluster."
  type        = string
  default     = "us-east-1"
}

variable "stream_governance_package" {
  description = "ESSENTIALS or ADVANCED. Schema rulesets require ADVANCED."
  type        = string
  default     = "ESSENTIALS"

  validation {
    condition     = contains(["ESSENTIALS", "ADVANCED"], var.stream_governance_package)
    error_message = "stream_governance_package must be ESSENTIALS or ADVANCED."
  }
}

variable "enable_schema_rules" {
  description = "Register CEL CONDITION rules from topic assertions. Requires ADVANCED."
  type        = bool
  default     = false
}

variable "create_topics" {
  description = "Create Kafka topics. Set false only when those topic addresses already exist and a state move is out of scope."
  type        = bool
  default     = true
}

variable "topics" {
  description = "Owned topics. Compatibility is always BACKWARD. Schema validation is always on when create_topics is true."
  type = list(object({
    name       = string
    partitions = number
    config     = map(string)
    schema     = string
    assertions = list(object({
      name = string
      expr = string
    }))
  }))
}

variable "tags" {
  description = "Stream Catalog tags. Names must match the Confluent tag grammar."
  type = list(object({
    name        = string
    description = string
  }))
}

variable "business_metadata" {
  description = "One business-metadata definition, bound to every owned topic."
  type = object({
    name        = string
    description = string
    attributes  = map(string)
  })
}

variable "flink" {
  description = "Flink statements to create, including Streaming Agent SQL when this module owns the agent. Null skips statements."
  type = object({
    rest_endpoint   = string
    organization_id = string
    environment_id  = string
    compute_pool_id = string
    principal_id    = string
    api_key         = string
    api_secret      = string
    catalog         = string
    database        = string
    statements = list(object({
      name = string
      sql  = string
    }))
  })
  default  = null
  nullable = true
}

variable "lightning_tables" {
  description = "Lightning Tables (confluent_rtce_topic) to create. Empty skips them."
  type = list(object({
    topic_name  = string
    description = string
  }))
  default = []
}
