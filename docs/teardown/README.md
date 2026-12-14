# Staged teardown — plan only

Post-deadline teardown for `detroit-transit-mesh` (`env-n9y8kv`) is staged here and is **not executed**. Nothing in this change calls Confluent or runs `terraform apply`.

| Piece | Where |
| --- | --- |
| Destroy set for the current state | [destroy-plan.txt](destroy-plan.txt) |
| What to export before destroy | [EVIDENCE_PRESERVATION.md](EVIDENCE_PRESERVATION.md) |
| Credit draft against the $400 envelope | [COST_ACCOUNTING.md](COST_ACCOUNTING.md) |
| Workflow that logs a real plan before any apply | [`.github/workflows/terraform-teardown.yml`](../.github/workflows/terraform-teardown.yml) |
| Tableflow Iceberg, not in serial 150 | [tableflow-iceberg-inventory.md](tableflow-iceberg-inventory.md) |

## Billable resources the destroy set covers

From state artifact `16697698816` (serial 150, 2026-12-13T21:37:53Z):

| Resource | ID | In the destroy set |
| --- | --- | --- |
| Environment `detroit-transit-mesh` (Stream Governance ADVANCED) | `env-n9y8kv` | yes — `confluent_environment.detroit_transit` |
| Standard Kafka cluster | `lkc-81owqp7` | yes — `confluent_kafka_cluster.detroit_transit` |
| Flink compute pool (`max_cfu = 5`; the pool itself is $0) | `lfcp-mvx85ox` | yes — `confluent_flink_compute_pool.detroit_transit` |
| Schema Registry | `lsrc-yoxm98j` | data source. Provider 2.x has no cluster resource. Deleting the environment removes it. |
| Topics in state | seven `detroit.transit.*` topics | yes — see the plan log |
| Admin service account and its cluster API key | `sa-kgmr6qm`, key `2QBKV3VUSK5LVVLT` | yes |

The same state also destroys the Flink and Schema Registry service accounts, their keys, role bindings, the Lightning Table on `detroit.transit.enriched.vehicle_positions`, and the governed schemas. **115** managed resources. **0** Flink statements. Statements stay billable until the gated run deletes them or the pool is gone.

[destroy-plan.txt](destroy-plan.txt) is an offline walk of that state. It is the set `terraform plan -destroy` targets. It is not the provider's stdout. The workflow produces that stdout on the runner, redacts it, uploads `terraform-destroy-plan-<run_id>`, and only then may apply the saved plan.

Tableflow Iceberg (PR #111) is a separate root, `terraform/tableflow-iceberg/`, with state artifact `terraform-state-tableflow`. It is not in the 115-resource set and has not been applied. Destroying artifact `16697698816` does not remove the bucket or the IAM role. That root's destroy is `terraform -chdir=terraform/tableflow-iceberg destroy` with Confluent and AWS credentials, after its own plan is logged. The main teardown workflow does not load `terraform-state-tableflow`. S3 charges are on the AWS account, outside the $400 envelope. Addresses: [tableflow-iceberg-inventory.md](tableflow-iceberg-inventory.md).

## Execution hold

Destroy inside the envelope is pre-approved only with the plan logged. Execution waits until the submission is filed and Atlas triggers it.

Plan only (refreshes state, deletes nothing):

```bash
gh workflow run terraform-teardown.yml
```

Execute (do not run from this change):

```bash
gh workflow run terraform-teardown.yml \
  -f confirm=DESTROY \
  -f atlas=ATLAS \
  -f submission_filed=FILED
```

Any other combination logs the plan (when the plan step succeeds) and refuses to apply it. `submission_filed=FILED` means the Streamhouse form has been submitted. The repo does not yet contain that filing. [SUBMISSION.md](../SUBMISSION.md) still has an empty business-problem paragraph.

Empty inputs are the plan-only path. A plan-only dispatch still reads Confluent. This staging did not dispatch it.
