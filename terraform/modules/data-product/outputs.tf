output "subjects" {
  description = "Schema Registry subjects this module registers, TopicNameStrategy value side."
  value       = [for name in keys(local.topic_map) : "${name}-value"]
}

output "topic_names" {
  description = "Owned topic names."
  value       = keys(local.topic_map)
}

output "compatibility_level" {
  description = "Subject compatibility applied to every owned subject."
  value       = "BACKWARD"
}

output "schema_validation" {
  description = "Topic config confluent.value.schema.validation when create_topics is true."
  value       = var.create_topics ? "true" : "not-managed"
}

output "tag_names" {
  description = "Stream Catalog tag names."
  value       = keys(confluent_tag.product)
}

output "business_metadata_name" {
  description = "Business metadata definition name."
  value       = confluent_business_metadata.product.name
}
