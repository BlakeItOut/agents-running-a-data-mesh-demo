# Plan fixture

This root calls `terraform/modules/data-product` for topic `mesh.container.plan.sample`.

That topic is not part of Detroit Transit Live. Do not apply this root.

`terraform validate` does not need credentials. `terraform plan` does. Supply Cloud API keys and the Schema Registry id from the live environment. Do not commit those values.

```bash
terraform -chdir=terraform/examples/data-product-container init -backend=false
terraform -chdir=terraform/examples/data-product-container validate
```

A plan that exits 0 lists creates for the sample topic, the JSON schema, the `BACKWARD` subject config, one tag, one tag binding, business metadata, and one business-metadata binding. It lists no Flink statement and no Lightning Table, because those inputs are null and empty. Schema rules stay off because the package is Essentials.
