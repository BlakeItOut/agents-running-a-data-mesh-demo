# data-product module

Stamps one data product container onto Confluent Cloud.

Every call registers, for each owned topic:

- a JSON schema on subject `<topic>-value`
- subject compatibility `BACKWARD`
- Stream Catalog tag bindings
- one business-metadata binding

When `create_topics` is true, the call also creates the topic with `confluent.value.schema.validation` set to `true`, after the schema resource.

`flink` adds `confluent_flink_statement` resources. Use that for Flink SQL and for a Streaming Agent when this module owns the agent. Leave `flink` null when a workflow already runs those statements.

`lightning_tables` adds `confluent_rtce_topic` resources. An empty list creates none.

`enable_schema_rules` registers CEL `CONDITION` rules. The provider documents rulesets as Stream Governance Advanced. This environment is Essentials. Leave the flag false and keep assertions in the product's `quality/assertions.yaml`.

`confluent_schema` sets `skip_validation_during_plan` so `terraform plan` does not POST the schema to Schema Registry. `terraform apply` still validates the schema. Do not apply a plan that used placeholder endpoints.

Do not point this module at a topic name that `terraform/topics.tf` or `terraform/insights_topic.tf` already manages. Plan the fixture in `terraform/examples/data-product-container` before attaching a new product to the live root. Do not apply the fixture.

The plan fixture is the worked call. Copy it, replace the topic name and the schema string, and review `terraform plan` before apply.
