# Build Events data product

The build's own control-plane event stream — **let the mesh build the mesh**.

| Artifact | Role |
| --- | --- |
| [`build-events.odps.yaml`](build-events.odps.yaml) | ODPS v1.1.0 product manifest |
| [`build-events.odcs.yaml`](build-events.odcs.yaml) | ODCS v3.2.0 contract on the `build-events` output port |
| [`schemas/event-envelope.schema.json`](schemas/event-envelope.schema.json) | JSON Schema for the event envelope |
| [`schemas/event-envelope.avsc`](schemas/event-envelope.avsc) | Avro-ready companion (enum symbols use `_` for dots) |

**Intended Kafka topic:** `detroit.mesh.build.events` (publish once the Confluent cluster from the Terraform scaffold is live). Until then, GitHub Actions materialize the same event semantics as CYCLELOG rows, labels, comments, and escalation issues.

## Event types

| Type | Meaning |
| --- | --- |
| `pr.opened` | Pull request opened |
| `pr.merged` | Pull request merged to `main` |
| `pr.closed` | Pull request closed without merge |
| `gate.passed` | `verify-gate` succeeded for a PR |
| `gate.failed` | `verify-gate` failed for a PR |
| `cycle.started` | A cycle unit began (backlog item claimed) |
| `cycle.completed` | Cycle finished; CYCLELOG line appended |
| `cycle.escalated` | Same item failed the gate twice → human exception queue |
| `budget.spent` | Ledger-worthy spend signal (payload carries amount) |

Envelope fields: `event_id`, `type`, `occurred_at`, `repo`, `pr_number`, `actor`, `payload`.

See [events/DESIGN.md](../../events/DESIGN.md) for how these events launch the next cycle agent.
