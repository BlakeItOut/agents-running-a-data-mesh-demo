# Build Events → ops event backbone

Extends PR #46's build-events product into the **single operational event
backbone** for this repo. Blake's doctrine: everything that might be context
for action must exist as an event; gardeners and builders consume **events**,
never clocks or dashboards.

| Artifact | Role |
| --- | --- |
| [`build-events.odps.yaml`](build-events.odps.yaml) | ODPS v1.1.0 product (maturity **M2**, v0.2.0) |
| [`build-events.odcs.yaml`](build-events.odcs.yaml) | ODCS v3.2.0 contract on output port `build-events` |
| [`schemas/event-envelope.schema.json`](schemas/event-envelope.schema.json) | JSON Schema for the envelope |
| [`schemas/event-envelope.avsc`](schemas/event-envelope.avsc) | Avro-ready companion (dots → `_` in enum symbols) |
| [`BILLING_SOURCES.md`](BILLING_SOURCES.md) | Honest sourcing for every billing.* event |

## Topic decision: `detroit.transit.ops.events`

**Pick:** dedicated ops topic `detroit.transit.ops.events` (declared in
`terraform/topics.tf`).

**Why not `detroit.transit.data_products`?** That topic is the governed
*product output* stream (Transit Live / Opportunity Scan shapes). Mixing
high-cardinality control-plane noise (gate flips, key orphans, usage
snapshots) into product consumers breaks ODCS expectations, retention, and
lineage demos. Ops events need their own contract, 30-day retention target,
and gardener consumers. Product ports stay product-shaped.

Until the topic is applied in Confluent, GitHub Actions write the same
envelopes to `artifacts/ops-events/ops-events.jsonl` and materialize side
effects (CYCLELOG, labels, comments, escalation issues).

## Event families

| Family | Types |
| --- | --- |
| **github.*** | `pr.opened`, `pr.merged`, `pr.closed`, `gate.passed`, `gate.failed`, `revert.opened`, `revert.merged`, `main.went_red`, `main.went_green`, `merge.enabled`, `merge.paused` |
| **billing.*** | `grokbuild.cycle_usage` (L1 push + `cost_class`), `grokbuild.usage_snapshot` (L2 delta-only), `confluent.spend_snapshot` (L3), `runrate` / `runrate_evaluated` / `runrate_below_target` / `operating_overrun` / `build_envelope_exhausted`, `budget.spent`, `budget.threshold_crossed` |
| **dataquality.*** | `feed.checked`, `contract.validation_failed`, `topic.freshness_breached`, `billing_drift_detected` |
| **agent.*** | `cycle.started`, `cycle.completed`, `cycle.escalated`, `dispatcher.launched`, `dispatcher.skipped`, `dispatcher.escalated` |
| **infra.*** | `terraform.planned`, `terraform.applied`, `key.created`, `key.deleted`, `key.orphan_detected` |

Full type strings are namespaced (`github.pr.merged`, …). Envelope fields:
`event_id`, `type`, `family`, `occurred_at`, `repo`, `pr_number`, `actor`,
`source`, `topic`, `payload`.

## Producers

| Family | Emitter |
| --- | --- |
| github.* / agent.* | `.github/workflows/cycle-events-*.yml` + `ops-events-main.yml` |
| infra.* | `.github/workflows/ops-events-infra.yml` (hooks terraform plan/apply) |
| billing.* | Three-layer stream ([BILLING_SOURCES.md](BILLING_SOURCES.md)): L1 `billing_layer1.py` (push), L2/L3 `ops-events-billing.yml` (polled), run-rate governor `run-rate-governor.yml` (reads the event log; does not read the dashboard) |
| dataquality.* | `.github/workflows/ops-events-dataquality.yml` |

Shared CLI: `python3 tools/ops_events/emit.py --type …` (file always; Kafka when creds present).

## Consumers

See [GARDENING.md](../../GARDENING.md) and [events/DESIGN.md](../../events/DESIGN.md).
Dispatcher remains **disabled-by-default**.
