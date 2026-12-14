# GARDENING — always-on maintenance cycles

Gardeners keep the path straight while builders accelerate.

They **report, groom, and flag**. They never merge feature code. They never delete branches, files, artifacts, or history — they flag spent surfaces for Blake.

Builders take [BACKLOG.md](BACKLOG.md) units per [CYCLES.md](CYCLES.md). Gardeners run the cycles below on the **event stream**, write findings into a sweep note, and land **BACKLOG** items for anything that needs a builder or a Blake decision.

Gardeners wake when an ops event in their family says something needs action — they do not poll clocks or refresh dashboards. Ops events live on `detroit.transit.ops.events` ([data-products/build-events/](data-products/build-events/); design: [events/DESIGN.md](events/DESIGN.md)). Automatic launch is **disabled by default** (`CYCLE_DISPATCH_ENABLED` / `GARDENER_DISPATCH_ENABLED` must both be opted in).

## Compressed-runway doctrine

The submission runway is on the order of **~36 hours**. The Confluent envelope is **deliberately being burned** on the critical path ([BUDGET.md](BUDGET.md)). Therefore:

| Old habit | Compressed rule |
| --- | --- |
| Day-scale cadences | **Hours and minutes** |
| Stale PR = idle >12h | Stale PR = idle **>30 minutes** |
| Maturity on a daily schedule | Maturity on **every merge that touches a product** |
| Doc-drift / backlog every few hours or daily | **Hourly** during the build |
| Gardeners poll public feeds themselves | Gardeners **consume `dataquality.*`** from the events backbone |
| Wait for the next scheduled cycle | **Blunt force:** when in doubt, **run the check again** |

Gardeners' **primary tool is the event stream** (ops/events backbone from [#76](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/76)). **Event type vocabulary is authoritative from that backbone** (`dataquality.*`, `billing.*`, `github.gate.*`, `agent.cycle.*`, topic `detroit.transit.ops.events`). This file keeps the seven compressed-runway **cycles**; where a cycle names the same concern as a #76 gardener role, use the wake/escalate event types in the gardener map below.

## Hard rules

| Rule | Meaning |
| --- | --- |
| No feature merges | A gardener opens gardening PRs only (docs, backlog grooming, cyclelog compression, flags). Never land product/feature code under a gardening hat. |
| No deletes | Never `git push --delete`, never remove workflow artifacts, never erase CYCLELOG rows, never destroy cloud resources. Flag for Blake. |
| Evidence over vibes | Every finding cites an event id/payload, command, PR URL, workflow run, or file path + timestamp. |
| Event-native cycles | Every cycle names its **trigger family**, **emits**, and **escalation event** (tables below). |
| One sweep artifact | Each full pass produces or updates a `GARDENING_SWEEP_N.md` (N increments) and patches [BACKLOG.md](BACKLOG.md). |
| Compress, don't erase | CYCLELOG consolidation shortens or summarizes bookkeeping; historical rows stay. |
| Blunt force | Prefer a redundant check over waiting. Re-fire the cycle on suspicion; do not sit on the next tick. |

## Gardener ↔ event map

Authoritative wake/escalate vocabulary from the ops event backbone (#76). Compressed-runway cycles below implement the same families.

| Gardener | Wakes on | Action | Escalate when |
| --- | --- | --- | --- |
| **feed** | `dataquality.feed.checked` with `verdict=fail` **twice consecutively** for the same `feed_id`; also `dataquality.topic.freshness_breached` | Diagnose DDOT/Open311/topic freshness; open fixer PR or mark feed degraded in contract limitations | Third consecutive failure or irreversible feed retirement judgment |
| **budget** | `billing.budget.threshold_crossed`; `billing.runrate`; `billing.runrate_evaluated`; `billing.operating_overrun`; `dataquality.billing_drift_detected`; L1/L2/L3 | Update BUDGET.md Run Rate / two-envelope actuals from the evaluation event; protect operating reserve; Confluent threshold handling | threshold_crossed; operating_overrun; 100% Confluent stop; material drift |
| **fleet** | `billing.runrate_below_target` (build variance < 0 on two governor evaluations); `billing.build_envelope_exhausted`; `agent.cycle.completed` with backlog remaining; `billing.runrate` | The run-rate governor `workflow_dispatch`es the dispatcher with the next launchable backlog items. The dispatcher launches; the governor does not. Exhausted → hold build; operating work continues | Human only if irreversible / out-of-policy |
| **gate-fixer** | `github.gate.failed`; `github.main.went_red`; `github.revert.opened` / `github.revert.merged` (and short-name aliases from [REVERTS.md](REVERTS.md)) | Fix the failing unit / main; coordinate with automated revert path on red main (never force-push) | Same unit fails gate twice → `agent.cycle.escalated` (human queue) |
| **infra** | `infra.key.orphan_detected`; `infra.terraform.planned` / `applied` anomalies; key create/delete audit | Reconcile declared↔actual; rotate/delete orphans within policy | Destroy / out-of-scaffold / >$80 single action |
| **contract** | `dataquality.contract.validation_failed` | Fix ODPS/ODCS or emitters so Bitol validation passes | Schema dispute needing human product judgment |
| **builder-next** | `github.pr.merged` / `agent.cycle.completed` with next BACKLOG named; `agent.cycle.started` via `cycle-ready` | Spawn next builder cycle (CYCLES.md) | N/A — escalation gardener owns human queue |
| **escalation** | `agent.cycle.escalated` (incl. `reason=revert_rate_budget` or `revert_rate_unknown`); `github.merge.paused`; `agent.dispatcher.escalated`; `billing.budget.threshold_crossed` | Open/assign GitHub issue to @BlakeItOut; **no further agent cycling** on that unit; on revert-rate breach ensure auto-merge stays paused per [STEERING.md](STEERING.md#merge-autonomy) / [REVERTS.md](REVERTS.md). Re-enable only by closing `auto-merge-paused` once the rolling rate is at or under budget, or by adding `auto-merge-reauthorized` | This *is* the human interface |

### Failure counting (feeds)

`dataquality.feed.checked` payloads carry `feed_id`, `liveness`, `freshness`, `verdict`, and `consecutive_failures`. The feed gardener wakes only when `consecutive_failures >= 2` (or on `topic.freshness_breached`). A single blip is an event — not a wake.

### Cron is for emitting, not deciding

Periodic workflows (billing snapshot, feed check) may run on a schedule **only** to *emit* snapshot/check events. Deciding to act is the gardener's job upon consuming those events (once dispatch is enabled). Until then, humans/agents read the JSONL artifacts and labels. Compressed-runway schedule ticks below remain as blunt-force catch nets during the ~36h build.

## Event model

### Families gardeners consume

| Family | Kind | Role |
| --- | --- | --- |
| `github.pr.*` | forge | PR opened / updated / idle / merged / checks |
| `github.push.*` | forge | Pushes to `main` or PR heads |
| `schedule.gardening.*` | schedule | Compressed timers (hourly / 30m) during the build window — catch nets only |
| `dataquality.*` | backbone | Authoritative: `dataquality.feed.checked`, `dataquality.topic.freshness_breached`, `dataquality.contract.validation_failed`, `dataquality.billing_drift_detected` — **not** gardener-owned HTTP polls |
| `billing.*` | backbone | `billing.budget.threshold_crossed`, `billing.runrate`, `billing.operating_overrun`, … |
| `product.*` | mesh | ODPS/ODCS paths changed; maturity claimed or raised |
| `github.gate.*` / `github.main.*` | verify | `github.gate.failed`, `github.main.went_red` |
| `agent.cycle.*` | cycles | `agent.cycle.completed`, `agent.cycle.escalated`, … |
| `infra.*` | backbone | `infra.key.orphan_detected`, `infra.terraform.planned` / `applied` |
| `manual.gardening.*` | manual | Blake or agent invokes a sweep |

### Families gardeners emit

| Family | Role |
| --- | --- |
| `gardening.findings.*` | Sweep findings (status, drift, freshness, maturity) |
| `gardening.backlog.*` | Backlog add / reorder / dedupe proposals landed in a gardening PR |
| `gardening.flag.*` | Dead-surface / close / Blake-attention flags (no deletes) |
| `gardening.escalate.*` | Escalation — human or hard-stop attention |

Until the backbone accepts publishes, write the same names into the sweep note / PR body as the emit log.

---

## Cycles

Every cycle table includes **Trigger family**, **Emits**, and **Escalation**.

### 1. Stale-PR sweep

| | |
| --- | --- |
| **Trigger family** | `github.pr.*` — primary: `github.pr.idle` when `updated_at` ages past **30 minutes** with no maintainer push/comment. Also `schedule.gardening.30m` as a blunt-force catch net. |
| **Scope** | All open PRs. Idle = no meaningful `updated_at` change for **>30 minutes**. |
| **Output** | Per idle PR: **status comment** (progress / blockers / rebase need) **or** **close recommendation** (superseded, abandoned, forever-dirty). Same text in the sweep note. Do not close or merge. |
| **Emits** | `gardening.findings.stale_pr` (per PR: number, idle_minutes, recommendation); `gardening.flag.pr_close` when recommending close |
| **Escalation** | `gardening.escalate.stale_pr_blockers` — critical-path PR idle >30m with no owner response after a status comment, or >3 idle critical-path PRs at once |
| **Verify** | Event payload and/or `gh pr list --state open` + idle minutes vs UTC now |

### 2. CYCLELOG consolidation

| | |
| --- | --- |
| **Trigger family** | `github.pr.merged` when the merge is bookkeeping-only (CYCLELOG/BACKLOG-only paths); also `schedule.gardening.hourly` during the build |
| **Scope** | [CYCLELOG.md](CYCLELOG.md) rows and open bookkeeping-only PRs that would duplicate or conflict |
| **Output** | Compressed summaries **above** the historical table; backlog/flag items to close superseded bookkeeping PRs. **Never delete or rewrite historical rows** |
| **Emits** | `gardening.findings.cyclelog_rollup`; `gardening.flag.pr_close` for superseded bookkeeping PRs |
| **Escalation** | `gardening.escalate.cyclelog_conflict` — merge would require rewriting history or inventing token numbers to "look clean" |
| **Verify** | History table row count unchanged; summary section present; no invented tokens |

### 3. Doc-drift check

| | |
| --- | --- |
| **Trigger family** | `schedule.gardening.hourly` **during the build** (required); also `github.pr.merged` / `github.push.main` when PLAN/README/DATA_SOURCES/infra docs change |
| **Scope** | Claims in [README.md](README.md), [DATA_SOURCES.md](DATA_SOURCES.md), and [PLAN.md](PLAN.md) vs live repo tree and live cluster (CLI/MCP/Actions when creds exist; else `UNVERIFIED` + backlog) |
| **Output** | Drift table (claim → observed → severity). BACKLOG items for material drift. Flag-only unless the gardening PR is explicitly a doc-drift patch |
| **Emits** | `gardening.findings.doc_drift`; `gardening.backlog.added` for material drift items |
| **Escalation** | `gardening.escalate.doc_drift_critical` — submission-facing claim (PLAN current state, live cluster, feed URLs) contradicted by live evidence |
| **Verify** | File paths + git / cluster / event citations with timestamps |

### 4. Backlog grooming

| | |
| --- | --- |
| **Trigger family** | `schedule.gardening.hourly` **during the build**; also `gardening.findings.*` from sibling cycles in the same sweep; `manual.gardening.sweep` |
| **Scope** | Entire [BACKLOG.md](BACKLOG.md) |
| **Output** | Deduped list; **deadline-risk ordering** (submission **Sun Dec 13, 2026 11:59 PM PST**); every open item has a **lane** (A platform / B contracts+UI / C ingest / D agent/tables / G garden / H human) and a **verification step** |
| **Emits** | `gardening.backlog.groomed` (ordering + lanes); `gardening.backlog.added` / `gardening.backlog.deduped` |
| **Escalation** | `gardening.escalate.backlog_blocked` — no unblocked critical-path item while runway remains, or HUMAN gate blocking the only critical path |
| **Verify** | No duplicate open intents; top unblocked item is critical-path; each open row names lane + verify |

### 5. Maturity re-verification

| | |
| --- | --- |
| **Trigger family** | `github.pr.merged` / `github.push.main` **whenever the merge touches a product** (`data-products/**`, ODPS/ODCS, or maturity claims) — **not** a standing schedule. Also `product.maturity.claimed` when a manifest sets/raises maturity. |
| **Scope** | Products touched by that merge; always re-check any product at **M3 or M4** if present on the resulting tree. (Levels: [MATURITY.md](MATURITY.md).) Live data decays — prior CYCLELOG evidence is not enough alone. |
| **Output** | Per-product evidence re-check: live flow, DQ/`dataquality.*`, lineage URL or CLI/MCP. Failures → backlog demote/fix; never silently lower maturity without a dedicated PR |
| **Emits** | `gardening.findings.maturity` (product, level, pass/fail, evidence refs) |
| **Escalation** | `gardening.escalate.maturity_decay` — claimed M3+ fails re-check, or a merge raises maturity without evidence |
| **Verify** | Manifest path + claimed level + evidence commands/URLs/events + pass/fail; **N/A** inventory if no M3+ |

### 6. Feed-freshness watch

| | |
| --- | --- |
| **Trigger family** | `dataquality.*` from the **events backbone** (**feed** gardener vocabulary wins): wake on `dataquality.feed.checked` with `verdict=fail` **twice consecutively** for the same `feed_id`, and on `dataquality.topic.freshness_breached`. Gardeners **do not** own standing HTTP polls of DDOT/Open311 as the primary loop. Blunt force: if the backbone is silent while the cluster should be live, emit escalation and optionally run one diagnostic check — then return to events. |
| **Scope** | Freshness of DDOT / Open311 (and producer/topic freshness) **as reported by** those `dataquality.*` events; map `feed_id` / topic attributes to workflows |
| **SLO** | Defined by backbone producers (failure counting: single blip is an event, not a wake; act at `consecutive_failures >= 2`) |
| **Output** | Freshness table sourced from events; backlog for dead producers, missing civic topics, or sustained feed/topic breaches |
| **Emits** | `gardening.findings.feed_freshness`; `gardening.backlog.added` on sustained stale/missing |
| **Escalation** | `gardening.escalate.feed_stale` — aligns with feed escalate: **third consecutive** failure or irreversible feed retirement judgment; also **backbone silence** during the build window |
| **Verify** | Event ids + payloads (`feed_id`, `verdict`, `consecutive_failures`) (+ optional single diagnostic `tools/verify/check_ddot_feeds.sh` only under blunt force / silence) |

### 7. Dead-surface cleanup

| | |
| --- | --- |
| **Trigger family** | `github.pr.merged` / `github.pr.closed` (branch may be spent); `schedule.gardening.hourly` catch net during the build |
| **Scope** | Remote branches whose PRs merged/closed; orphan feature branches; spent workflow artifacts; superseded docs still presented as current |
| **Output** | Flag list for **Blake** (branch names, artifact ids, paths). No deletions |
| **Emits** | `gardening.flag.dead_branch`; `gardening.flag.spent_artifact`; `gardening.flag.superseded_file` |
| **Escalation** | `gardening.escalate.dead_surface_risk` — secrets-bearing artifact flagged, or superseded doc still linked from submission/PLAN as authoritative |
| **Verify** | Branch list vs open PRs; Actions artifacts list; doc paths cited |

---

## Named schedule ticks (compressed)

| Trigger name | Interval | Purpose |
| --- | --- | --- |
| `schedule.gardening.30m` | every **30 minutes** | Stale-PR catch net (`github.pr.idle` may lag) |
| `schedule.gardening.hourly` | every **hour** during the build | Doc-drift + backlog grooming (+ dead-surface catch net, CYCLELOG roll-up) |
| `manual.gardening.sweep` | on demand | Full or single-cycle blunt-force pass |

Day-scale schedules (`daily`, `4h`) are **retired** for this runway. Cron ticks **emit** catch-net signals; deciding to act remains event-driven per the gardener map.

---

## Sweep procedure (full pass)

1. Note UTC timestamp and git SHA of `main`.
2. Run cycles **1 → 7** (or the subset named by the triggering event). **When in doubt, run again** — do not wait for the next hourly/30m tick.
3. Write `GARDENING_SWEEP_N.md` with findings **and an emit log** (event names + key attributes).
4. Patch [BACKLOG.md](BACKLOG.md) (groom + add items the sweep surfaced).
5. Optionally append a CYCLELOG summary pointer (gardening is not a builder unit; do not invent gate results).
6. Open **one gardening PR**. Do not merge it yourself.

## References

- Envelope + producers: [data-products/build-events/](data-products/build-events/)
- Dispatcher design: [events/DESIGN.md](events/DESIGN.md)
- Revert-rate budget + auto-revert ledger: [REVERTS.md](REVERTS.md)
- Budget 80% line + token run rate: [BUDGET.md](BUDGET.md)
- Builder loop: [CYCLES.md](CYCLES.md)
- Ordered work: [BACKLOG.md](BACKLOG.md)
- Mission: [STEERING.md](STEERING.md)
- Gate: [VERIFY.md](VERIFY.md)
- First sweep: [GARDENING_SWEEP_1.md](GARDENING_SWEEP_1.md) (ran under pre-compression 12h idle doctrine; subsequent sweeps use this file)
- Second sweep: [GARDENING_SWEEP_2.md](GARDENING_SWEEP_2.md) (stale-PR consolidation: #31, #41, #43, #46, #49, #51 → close recommendations; CYCLELOG roll-up)
