# GARDENING — event-woken keepers

Gardeners are agents that **keep the mesh healthy**. They do not poll clocks
or refresh dashboards. They wake when an ops event in their family says
something needs action.

Builders open feature PRs from [BACKLOG.md](BACKLOG.md) /
[CYCLES.md](CYCLES.md). Gardeners open fix/maintain PRs (or escalate) from
events on `detroit.transit.ops.events`.

Dispatcher design: [events/DESIGN.md](events/DESIGN.md). Automatic launch is
**disabled by default** (`CYCLE_DISPATCH_ENABLED` / `GARDENER_DISPATCH_ENABLED`
must both be opted in).

## Gardener ↔ event map

| Gardener | Wakes on | Action | Escalate when |
| --- | --- | --- | --- |
| **feed** | `dataquality.feed.checked` with `verdict=fail` **twice consecutively** for the same `feed_id`; also `dataquality.topic.freshness_breached` | Diagnose DDOT/Open311/topic freshness; open fixer PR or mark feed degraded in contract limitations | Third consecutive failure or irreversible feed retirement judgment |
| **budget** | `billing.budget.threshold_crossed`; `billing.runrate`; `billing.operating_overrun`; `dataquality.billing_drift_detected`; L1/L2/L3 | Update BUDGET.md Run Rate / two-envelope actuals; protect operating reserve; Confluent threshold handling | threshold_crossed; operating_overrun; 100% Confluent stop; material drift |
| **fleet** | `billing.runrate_below_target` (build variance < 0 twice); `billing.build_envelope_exhausted`; `agent.cycle.completed` with backlog remaining; `billing.runrate` | Launch next BACKLOG item against **build envelope**; below-target → launch more build agents; exhausted → completion (hold build; operating continues for Sunday) | Human only if irreversible / out-of-policy |
| **gate-fixer** | `github.gate.failed`; `github.main.went_red`; `github.revert.opened` / `github.revert.merged` (and short-name aliases from [REVERTS.md](REVERTS.md)) | Fix the failing unit / main; coordinate with automated revert path on red main (never force-push) | Same unit fails gate twice → `agent.cycle.escalated` (human queue) |
| **infra** | `infra.key.orphan_detected`; `infra.terraform.planned` / `applied` anomalies; key create/delete audit | Reconcile declared↔actual; rotate/delete orphans within policy | Destroy / out-of-scaffold / >$80 single action |
| **contract** | `dataquality.contract.validation_failed` | Fix ODPS/ODCS or emitters so Bitol validation passes | Schema dispute needing human product judgment |
| **builder-next** | `github.pr.merged` / `agent.cycle.completed` with next BACKLOG named; `agent.cycle.started` via `cycle-ready` | Spawn next builder cycle (CYCLES.md) | N/A — escalation gardener owns human queue |
| **escalation** | `agent.cycle.escalated` (incl. `reason=revert_rate_budget`); `billing.budget.threshold_crossed` | Open/assign GitHub issue to @BlakeItOut; **no further agent cycling** on that unit; on revert-rate breach ensure auto-merge stays paused per [STEERING.md](STEERING.md) / [REVERTS.md](REVERTS.md) | This *is* the human interface |

## Failure counting (feeds)

`dataquality.feed.checked` payloads carry `feed_id`, `liveness`, `freshness`,
`verdict`, and `consecutive_failures`. The feed gardener wakes only when
`consecutive_failures >= 2` (or on `topic.freshness_breached`). A single
blip is an event — not a wake.

## Cron is for emitting, not deciding

Periodic workflows (billing snapshot, feed check) may run on a schedule **only**
to *emit* snapshot/check events. Deciding to act is the gardener's job upon
consuming those events (once dispatch is enabled). Until then, humans/agents
read the JSONL artifacts and labels.

## References

- Envelope + producers: [data-products/build-events/](data-products/build-events/)
- Revert-rate budget + auto-revert ledger: [REVERTS.md](REVERTS.md)
- Budget 80% line + token run rate: [BUDGET.md](BUDGET.md)
- Cycle protocol: [CYCLES.md](CYCLES.md)
- Steering: [STEERING.md](STEERING.md)
