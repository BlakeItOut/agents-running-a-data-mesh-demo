# Ops-event dispatcher design

How operational events launch **builders** and **gardeners** — without
polling clocks or dashboards.

Automatic dispatch is **not enabled**. Stubs are `workflow_dispatch` only and
hard-gated by repository variables.

Canonical topic: **`detroit.transit.ops.events`**
(see `data-products/build-events/README.md` for why not `data_products`).

## Pipeline

```
 GitHub / Terraform / feeds / agents
              │
              ▼
   ops-events-*.yml + tools/ops_events/emit.py
              │
              ├─► artifacts/ops-events/ops-events.jsonl
              ├─► labels / CYCLELOG / issues (github.* / agent.*)
              └─► Kafka detroit.transit.ops.events (when creds present)
                        │
                        ▼
              gardener / builder dispatcher (DISABLED by default)
                        │
                        ▼
              repository_dispatch and/or Cursor Cloud Agents API
```

## Event → consumer

| Event family / type | Consumer (GARDENING.md) | Workflow producers |
| --- | --- | --- |
| `github.pr.merged` → `agent.cycle.completed` | builder-next | `cycle-events-pr.yml` |
| `github.gate.failed` / `github.main.went_red` | gate-fixer | `cycle-events-gate.yml`, `ops-events-main.yml` |
| `agent.cycle.escalated` | escalation (human) | `cycle-events-gate.yml` |
| `github.revert.*` | gate-fixer / builder-next | `cycle-events-pr.yml` |
| `billing.budget.threshold_crossed` | budget + escalation | `ops-events-billing.yml` (derived) |
| `billing.grokbuild.cycle_usage` | budget (observe) | **Layer 1 push** — agent `billing_layer1.py` |
| `billing.grokbuild.usage_snapshot` | budget (observe) | **Layer 2 polled** — delta-only dashboard snapshot |
| `billing.confluent.spend_snapshot` | budget (observe) | **Layer 3 polled** — Costs API (+ Metrics proxy) |
| `dataquality.billing_drift_detected` | budget + contract | Layer 3 reconcile vs ledger |
| `billing.runrate` | budget (update BUDGET.md Run Rate / envelopes) | After every L1/L2 emit (`billing_runrate.py`); per-class + combined |
| `billing.runrate_below_target` | fleet + escalation | Two consecutive **build** variance_pct < 0 → launch more build agents |
| `billing.operating_overrun` | budget + escalation | Operating burn ahead of protected reserve |
| `billing.build_envelope_exhausted` | fleet | Completion signal near deadline (not an alarm) |
| `dataquality.feed.checked` (fail ×2) | feed | `ops-events-dataquality.yml` |
| `dataquality.contract.validation_failed` | contract | `ops-events-dataquality.yml` |
| `infra.terraform.*` / `infra.key.*` | infra | `ops-events-infra.yml` |

## Launch mechanisms (enable later)

### A. GitHub `repository_dispatch`

1. Dispatcher receives a contracted wake event (or `cycle-ready` label).
2. POSTs `repository_dispatch` with `event_type: gardener-wake` or `cycle-start`
   and client payload (`gardener`, `event_id`, `type`, `backlog_item`, `pr_number`).
3. Consumer workflow starts the agent path.

**Secret (placeholder name):** `CYCLE_DISPATCH_TOKEN`

### B. Cursor Cloud Agents API

1. Dispatcher maps event → gardener prompt from GARDENING.md.
2. Creates a Cloud Agent run on this repo (branch from `main` only; no stacks).
3. Agent opens its own PR; never merges itself.

**Secret (placeholder name):** `CURSOR_API_KEY`

## Enablement checklist (out of band)

1. Repo secrets `CURSOR_API_KEY` and/or `CYCLE_DISPATCH_TOKEN` (UI only).
2. Repo variables `CYCLE_DISPATCH_ENABLED=true` **and** `GARDENER_DISPATCH_ENABLED=true`.
3. Keep `.github/workflows/cycle-dispatch-stub.yml` on `workflow_dispatch` until trusted.
4. Confirm least-privilege permissions; never put secrets in git or event payloads.
5. Apply Terraform topic `detroit.transit.ops.events` when ready to publish live.

## Explicit non-goals (this PR)

- No automatic agent launch on merge, gate failure, or feed blip.
- No `terraform apply` from this PR (topic is **declared** only; plan is the gate).
- No fabricated billing API numbers — see BILLING_SOURCES.md.
- No stacked PRs.
