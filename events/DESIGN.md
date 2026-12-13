# Ops-event dispatcher design

How operational events launch **builders** and **gardeners**.

The actuator is [`.github/workflows/dispatcher.yml`](../.github/workflows/dispatcher.yml),
documented in [DISPATCHER.md](../DISPATCHER.md). It launches a Cursor cloud agent
when a PR merges, when verify-gate fails, and on a 15-minute catch-net during
the build window (`billing.runrate_below_target`). The same workflow squash-merges
PRs that have earned it (verify-gate success on the current head, `CLEAN`, revert
budget held). A clock tick alone does not start work. A revert-rate breach emits
`github.merge.paused` and stops the sweep.
[`.github/workflows/cycle-dispatch-stub.yml`](../.github/workflows/cycle-dispatch-stub.yml)
stays a manual `workflow_dispatch` escape hatch and remains hard-disabled.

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
              dispatcher.yml (see DISPATCHER.md)
                        │
                        ▼
              repository_dispatch and/or Cursor Cloud Agents API
```

## Event → consumer

| Event family / type | Consumer (GARDENING.md) | Workflow producers |
| --- | --- | --- |
| `github.pr.merged` → `agent.cycle.completed` | builder-next | `cycle-events-pr.yml` |
| `github.gate.failed` / `github.main.went_red` | gate-fixer | `cycle-events-gate.yml`, `ops-events-main.yml` |
| `agent.cycle.escalated` / `github.merge.paused` | escalation (human) | `cycle-events-gate.yml`, merge sweep in `dispatcher.yml` |
| `github.revert.*` | gate-fixer / builder-next | `cycle-events-pr.yml` |
| `billing.budget.threshold_crossed` | budget + escalation | `ops-events-billing.yml` (derived) |
| `billing.grokbuild.cycle_usage` | budget (observe) | **Layer 1 push** — agent `billing_layer1.py` |
| `billing.grokbuild.usage_snapshot` | budget (observe) | **Layer 2 polled** — delta-only dashboard snapshot |
| `billing.confluent.spend_snapshot` | budget (observe) | **Layer 3 polled** — Costs API (+ Metrics proxy) |
| `dataquality.billing_drift_detected` | budget + contract | Layer 3 reconcile vs ledger |
| `billing.runrate` | budget (update BUDGET.md Run Rate / envelopes) | After every L1/L2 emit (`billing_runrate.py`); per-class + combined |
| `billing.runrate_evaluated` | budget (observe the loop) | Run-rate governor, every 30 minutes (`run-rate-governor.yml`); actual, required, verdict, action |
| `billing.runrate_below_target` | fleet + escalation | Two consecutive governor evaluations with **build** variance_pct < 0. Governor `workflow_dispatch`es the dispatcher; it does not launch agents |
| `billing.operating_overrun` | budget + escalation | Operating burn ahead of protected reserve |
| `billing.build_envelope_exhausted` | fleet | Completion signal near deadline (not an alarm) |
| `dataquality.feed.checked` (fail ×2) | feed | `ops-events-dataquality.yml` |
| `dataquality.contract.validation_failed` | contract | `ops-events-dataquality.yml`, [Detroit runtime assertions](../tools/data_quality/) |
| `dataquality.topic.freshness_breached` | feed | [Detroit runtime assertions](../tools/data_quality/) |
| `infra.terraform.*` / `infra.key.*` | infra | `ops-events-infra.yml` |

## Launch mechanisms (enable later)

### A. GitHub `repository_dispatch`

1. Dispatcher receives a contracted wake event (or `cycle-ready` label).
2. POSTs `repository_dispatch` with `event_type: gardener-wake` or `cycle-start`
   and client payload (`gardener`, `event_id`, `type`, `backlog_item`, `pr_number`).
3. Consumer workflow starts the agent path.

**Secret (placeholder name):** `CYCLE_DISPATCH_TOKEN`

### B. Cursor Cloud Agents API

Implemented by `tools/dispatcher/dispatch.py` (see [DISPATCHER.md](../DISPATCHER.md)).

1. Dispatcher maps the trigger to a role (`builder`, `gate-fixer`, or `fleet`).
2. `POST https://api.cursor.com/v1/agents` with `prompt.text` and `repos[0].url` / `startingRef` (`main` for a new backlog item, the PR head for a fixer).
3. Agent opens its own PR; never merges itself.
4. Every decision is an `agent.dispatcher.launched` / `skipped` / `escalated` envelope on `artifacts/ops-events/ops-events.jsonl`.

**Secret:** `CURSOR_API_KEY` (repository secret; absent → one fail-soft log line, exit 0).

## Enablement checklist (out of band)

1. Repo secrets `CURSOR_API_KEY` and/or `CYCLE_DISPATCH_TOKEN` (UI only).
2. Repo variables `CYCLE_DISPATCH_ENABLED=true` **and** `GARDENER_DISPATCH_ENABLED=true`.
3. Keep `.github/workflows/cycle-dispatch-stub.yml` on `workflow_dispatch` until trusted.
4. Confirm least-privilege permissions; never put secrets in git or event payloads.
5. Apply Terraform topic `detroit.transit.ops.events` when ready to publish live.

## Explicit non-goals

- The dispatcher does not `terraform apply` and does not fabricate billing numbers — see BILLING_SOURCES.md.
- No stacked PRs. Agents branch from `main` (or the failing PR's head) and open one PR.
- Feed blips stay on the feed gardener's own event path; this actuator does not launch on `dataquality.*`.
