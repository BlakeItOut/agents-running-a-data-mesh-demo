# Reconcile diagnosis for PR #99

Actions run [49164751269](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49164751269) failed `terraform plan` on head `32aea752`. The plan line was `Plan: 2 to add, 2 to change, 61 to destroy.` Plan then exited 1 while refreshing Schema Registry tags, schemas, and business metadata: `schema_registry_rest_endpoint` or `resource.rest_endpoint` must be set.

That destroy set is the schema-governance resources in terraform-state artifact `16698166947`: `confluent_api_key.schema_registry`, `confluent_service_account.schema_governance`, the two schema-governance role bindings, `confluent_tag.mesh`, and the tag bindings. Those addresses exist in `terraform/schemas.tf` on `main` (landed with the Stream Governance rebase, #92). They do not exist at the PR's merge base `0410991`. The PR did not edit a `.tf` file. Planning that older tree against the current state treats the live schema resources as absent from configuration and tries to destroy them. Refresh of those orphaned state objects is what exited 1.

The two adds were `detroit.transit.insight_input` and `detroit.transit.insights`. The two in-place updates dropped `max.message.bytes` on the enriched topic and on `detroit.transit.ops.events`. A later reconcile on a branch that contains `main`'s Terraform, run [49167263908](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49167263908), planned `3 to add, 3 to change, 0 to destroy` and the job succeeded. Exit code 2 (drift) does not fail that workflow. Exit code 1 does.

Merging `main` puts `schemas.tf` back in the tree, so this branch no longer plans those 61 destroys. The cell topic `detroit.transit.dim.gtfs_route_stop_cell` is on the cluster (confirmed `2026-12-14`) and is still absent from `terraform/topics.tf` and from the state topic list. It is declared on the Transit Live ODPS as not in Terraform. Adopting it requires an import. This change does not apply Terraform.

`main.tf` declares `stream_governance.package = ADVANCED`. The live environment is ADVANCED. An apply of this tree would not be a downgrade to ESSENTIALS.
