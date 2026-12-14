variable "confluent_cloud_api_key" {
  description = "Confluent Cloud API Key (organization-level). Also accepted via CONFLUENT_CLOUD_API_KEY / TF_VAR_confluent_cloud_api_key."
  type        = string
  sensitive   = true
}

variable "confluent_cloud_api_secret" {
  description = "Confluent Cloud API Secret (organization-level). Also accepted via CONFLUENT_CLOUD_API_SECRET / TF_VAR_confluent_cloud_api_secret."
  type        = string
  sensitive   = true
}

variable "environment_name" {
  description = "Display name of the Confluent Cloud environment"
  type        = string
  default     = "detroit-transit-mesh"
}

variable "cluster_name" {
  description = "Display name of the Kafka cluster"
  type        = string
  default     = "detroit-transit-cluster"
}

variable "flink_compute_pool_name" {
  description = "Display name of the Flink compute pool"
  type        = string
  default     = "detroit-transit-flink-pool"
}

variable "cloud_provider" {
  description = "Cloud provider for the cluster and Flink pool (AWS, GCP, or AZURE)"
  type        = string
  default     = "AWS"
}

variable "region" {
  description = "Cloud provider region (Kafka cluster and Flink pool must match)"
  type        = string
  default     = "us-east-1"
}

variable "cluster_availability" {
  description = "Availability zone configuration (SINGLE_ZONE or MULTI_ZONE)"
  type        = string
  default     = "SINGLE_ZONE"
}

variable "flink_max_cfu" {
  description = "Max Confluent Flink Units for the compute pool (5, 10, 20, 30, 40, or 50)"
  type        = number
  default     = 5
}

variable "topic_partitions" {
  description = "Default number of partitions for Detroit transit topics"
  type        = number
  default     = 6
}

variable "topic_config" {
  description = "Default topic configuration"
  type        = map(string)
  default = {
    "retention.ms"   = "604800000" # 7 days
    "segment.ms"     = "86400000"  # 1 day
    "cleanup.policy" = "delete"
  }
}

variable "dim_topic_config" {
  description = "Compacted topic configuration for static GTFS dimension topics"
  type        = map(string)
  default = {
    "cleanup.policy" = "compact"
    "retention.ms"   = "-1"
    "segment.ms"     = "86400000"
  }
}

variable "enable_flink_statements" {
  description = "When true, Terraform manages Flink IAM (statement runner + Flink API key) for C4 enrichment."
  type        = bool
  default     = true
}

variable "enable_tableflow_iceberg" {
  description = "Materialize detroit.transit.enriched.vehicle_positions and detroit.transit.insights to Apache Iceberg in a customer S3 bucket (AWS us-east-1) via Tableflow. Plans that include these resources need AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY. Targeted plans of other resources can set this false only while the resources are not yet in state."
  type        = bool
  default     = true
}

variable "tableflow_s3_bucket_prefix" {
  description = "Prefix for the Tableflow Iceberg bucket. The account id is appended so the name is unique. Region is AWS us-east-1."
  type        = string
  default     = "detroit-transit-tableflow"
}

variable "enable_flink_tf_statements" {
  description = "When true, Terraform also creates Flink SQL statements. Prefer false — deploy via the flink-statements Actions workflow (Flink Statements API) so SQL can be iterated without TF waits on FAILED statements."
  type        = bool
  default     = false
}
