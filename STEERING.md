# STEERING — Streamhouse Builders Day 2026

North star for this repo's Detroit public-data track: **prompt → data product**.

## Mission

A resident or planner describes a question in plain language and gets a governed, trustworthy data product built from Detroit's public data.

## Products (in order)

1. **Detroit Transit Live** — DDOT GTFS-Realtime spine enriched with static GTFS and the city portal's schools layer.
2. **Detroit Opportunity Scan** — composite that joins transit, schools, 311, demolitions, and land-bank data to rank the city's best strategic opportunities and run what-if scenarios.

## Budget envelope

```
ENVELOPE_USD = 400
```

Single pre-authorized spend envelope: **$400 against the Confluent Cloud account credit**, through the submission deadline **Sun Dec 13, 2026 11:59 PM PST**. The burn-down is a **plan**, not just a cap — full allocation, path-to-zero trajectory, and ledger live in [BUDGET.md](BUDGET.md).

**Eligible spend:** Confluent Cloud for this project only, within Terraform scaffold defaults from PR #33 (Standard cluster, Flink compute pool max 5 CFU, AWS us-east-1). Outside that scope → escalate.

**Planned allocation only.** Every dollar is assigned in advance to a [BUDGET.md](BUDGET.md) line item mapped to a [BACKLOG.md](BACKLOG.md) item and a time window. No unallocated slush. Unplanned spend requires a **plan amendment PR** through the verification gate.

**Value test:** Spend only when it serves a [BACKLOG.md](BACKLOG.md) item on the critical path to submission. No speculative or nice-to-have resources.

**Per-action cap:** A single action costing more than **20% of the envelope ($80)** escalates instead of proceeding.

**Path to zero.** Planned remaining balance descends by checkpoint (Fri, Sat, Sun pre-submission) to approximately zero at the deadline; after submission, teardown closes the budget at literal zero. Actuals log against the plan at each spend.

**Variance:** Actual burn ahead of the planned trajectory by more than **20%** at any checkpoint → escalate with the variance explained. Underspend against plan at a checkpoint → report in [CYCLELOG.md](CYCLELOG.md) (usually a slipped step).

## Revert-rate budget

Definitions, event types, and live ledger: [REVERTS.md](REVERTS.md). *(Landed via #75 — authoritative for revert policy.)*

```
REVERT_RATE_BUDGET_ROLLING_7D = 0.01   # 1%
```

**Budget:** the **rolling 7-day revert rate** (reverted merges / total PR merge commits in the window) must stay **under 1%**. The pause comparison, shared with the G1 machinery, is `rate > budget`. A rate above 1% pauses auto-merge in that same cycle.

**Why 1%:** The dispatcher squash-merges without a person in the path ([Merge autonomy](#merge-autonomy)). The previous 10% band allowed about two reverted merges in a busy week before stopping. That is too loose once landings are unattended. At recent velocity (~19 merges / 7d), one revert is about 5% and pauses the loop immediately. Lifetime seed history in [REVERTS.md](REVERTS.md) (6.67%, 3/45) is not the control input. The sweep reads the rolling 7-day rate only.

**Event-driven (not a daily job):** every merge emits the ledger fields [REVERTS.md](REVERTS.md) needs (`pr.merged` / canonical `github.pr.merged` payload). The rolling rate is recomputable at any moment from the ops event stream on `detroit.transit.ops.events` ([data-products/build-events/](data-products/build-events/)) **and** git history. The auto-revert path emits `revert.opened` / `revert.merged` (canonical `github.revert.*` in that product; CI also writes short names under `artifacts/build-events/` per [REVERTS.md](REVERTS.md)). Crossing the budget **in the same cycle** emits `cycle.escalated` / `agent.cycle.escalated` and **pauses auto-merge immediately** (disable auto-merge on open PRs + escalation issue) — no waiting for a human to notice a dashboard.

**When over budget (same cycle):**

1. Emit `cycle.escalated` (`reason=revert_rate_budget`) into the event stream.
2. **Pause auto-merge immediately** — `gh pr merge --disable-auto` on open PRs; open/keep an escalation issue labeled `auto-merge-paused` / `cycle-escalated` for Blake.
3. Resume auto-merge only after the rolling 7-day rate is **at or under 1%** again and the `auto-merge-paused` issue is closed, or Blake explicitly re-authorizes (label `auto-merge-reauthorized` on that issue). See [Merge autonomy](#merge-autonomy).

**Automated revert on red main:** after a merge, verify-gate runs on `push` to `main`. If red, CI opens a revert PR for the identified offending landing (label `automated-revert`, body links the failing run) and emits `revert.opened`. Never force-push; never push the revert directly to `main`. Landing that PR emits `revert.merged`. If attribution is ambiguous, CI uses the safest tip-most landing only — see [REVERTS.md](REVERTS.md).

**Same-cycle logging:** every revert — human or automated — appends a row to [REVERTS.md](REVERTS.md) **and** a matching row to [CYCLELOG.md](CYCLELOG.md) in the **same cycle** (same date/unit context), in addition to the event emissions above. Missing either log is incomplete.

## Merge autonomy

The dispatcher is the only merge actuator ([`.github/workflows/dispatcher.yml`](.github/workflows/dispatcher.yml), [`tools/dispatcher/merge_sweep.py`](tools/dispatcher/merge_sweep.py)). It does not launch an agent to merge, and it does not wait for a person. GitHub's own auto-merge is armed by that same sweep, on every cycle. There is no second workflow.

This is not a looser bar. The verification gate, the 1% revert-rate budget, the two-failure rule, and the self-PR rule are the standard, and they stay as strict as they are. A person standing in the merge path added no fact those checks do not already encode. When a class of change cannot be judged by the gate, the fix is a new sensor in verify-gate, not a restored human merge.

### What merges

An open pull request is squash-merged with the Actions token when all of these hold:

- Base branch is `main`, and the PR is not a draft.
- The `verify-gate` check run concluded `SUCCESS` on the **current** head SHA.
- `mergeStateStatus` is `CLEAN` and `mergeable` is `MERGEABLE`.
- It is not this sweep's own PR (the `pull_request` event's number, the checkout's open PR when the workflow is not running on `main`, or a head SHA equal to this run's SHA off `main`).
- The two-failure rule is clear for that PR (no `cycle-escalated` label, and fewer than two distinct `github.gate.failed` runs).
- [BACKLOG.md](BACKLOG.md) does not mark that PR close or superseded.
- The rolling 7-day revert rate was measured and is not over budget, and no open `auto-merge-paused` issue or pause sentinel is holding the sweep (unless Blake re-authorized).

The merge API is called with that head SHA. If the head moved after the gate run was read, GitHub rejects the merge and the sweep records `head_moved`. It does not retry against the new head in the same decision.

### What the sweep arms, and what it skips

On every cycle the sweep enables squash auto-merge on an agent PR (a `cursor/`, `dependabot/`, `renovate/`, or `automated-revert/` head, a bot author, or a `dispatcher-item` marker) when verify-gate is `SUCCESS` on the current head, auto-merge is not already on, and the merge state is not `UNSTABLE` or `UNKNOWN`. That switch is what lets GitHub land the PR. A green fleet with the switch left off stalls even when the branch rule already allows the merge. `UNSTABLE` means some check on that head failed. The sweep does not arm it. If that check should block every landing, add it to verify-gate. A `DIRTY` agent PR may still be armed so GitHub can land it once the conflict is gone and the required checks are green. A `CLEAN` head is not armed before verify-gate has succeeded on that SHA. A `BLOCKED` agent PR may be armed while the gate is still running, so the landing is not waiting on the next person. A `CLEAN` PR that already has auto-merge, and any non-agent PR that is `CLEAN` with the gate green, is squash-merged by the Actions token with the head SHA pinned.

Everything else is a skip with a reason: `draft`, `base_not_default`, `backlog_marked_close`, `two_gate_failures`, `self_pr`, `head_moved`, `gate_not_success`, `gate_sha_unknown`, `not_clean`, `conflicting`, `merge_state_unknown`, `merge_rejected`, `auto_merge_enable_failed`, `auto_merge_pending`.

### What pauses it

The sweep merges nothing, arms nothing, and emits `github.merge.paused` when any of these hold:

| Halt | `reason` | Also emits |
| --- | --- | --- |
| Rolling 7-day rate **>** `REVERT_RATE_BUDGET_ROLLING_7D` | `revert_rate_budget` | `agent.cycle.escalated` (`reason=revert_rate_budget`). The G1 script disables auto-merge on open PRs and keeps the `auto-merge-paused` issue. |
| Rate could not be computed | `revert_rate_unknown` | `agent.cycle.escalated` (`reason=revert_rate_unknown`). No issue is opened for a single unreadable rate. The label `auto-merge-reauthorized` does **not** waive this. |
| Open issue labeled `auto-merge-paused`, or `artifacts/build-events/auto-merge-pause.json` has `paused: true` | `auto_merge_paused` | Merges stay stopped until that signal is cleared. |

A breached budget never fails open. The sweep does not keep merging while it waits for a person to notice.

### How a human re-enables

1. If the rolling 7-day rate is back at or under 1%, close the open issue labeled `auto-merge-paused`. The next sweep resumes.
2. To resume while the rate is still over budget, add the label `auto-merge-reauthorized` to that issue. Removing the label returns the pause. Closing the issue does not override a rate that is still over budget.
3. An unreadable rate resumes on its own once `tools/reverts/compute_metrics.py` can read HEAD. No label clears it.

### When it runs, and what it emits

| Trigger | Role |
| --- | --- |
| `check_suite` `completed` whose check runs include `verify-gate` | Merge as soon as the gate finishes. Other suites exit without a sweep. |
| `workflow_run` completed for workflow `verify-gate` | Same sweep, including a failing gate (that PR is not earned; other open PRs still are). |
| `schedule` `*/15 * * * *` | Backstop. Not a reason to launch a merge agent. |
| `workflow_dispatch` trigger `merge_sweep` | Manual. `dry_run` defaults to true. |

Every sweep emits `agent.cycle.started` and `agent.cycle.completed` (`role=fleet`, `backlog_item=merge-sweep`). Each landing emits `github.pr.merged` (payload `sha`, `subject`, `kind=squash`, `is_revert_landing`, `automated`, `gate_run_url`, per PR #76). Each skip emits `agent.dispatcher.skipped` with `reason`. Arming emits `github.merge.enabled`. A halt emits `github.merge.paused`. The same table is written to the workflow step summary. Dry-run sets `payload.dry_run` and does not call the merge or auto-merge APIs.

## Principles

- **Contracts first.** Every product is an ODPS v1.1.0 manifest with ODCS contracts on its ports, validated against Bitol's official schemas. A new product is a container. Copy `products/_template` and follow [CONTAINER.md](CONTAINER.md). The definition is [products/SPEC.md](products/SPEC.md).
- **Prove it works against the real artifact, not the diff.** Gate checks run on what lands in the tree.
- **Declared state ↔ actual state.** Terraform (declared) is always reconciled with Confluent CLI/MCP read-backs (actual).
- **Event-driven loop.** A merged PR spawns the next backlog cycle; a red gate wakes a fixer. No agent waits to be launched by hand once the loop is running. Gardeners/builders consume **events**, never clocks or dashboards ([GARDENING.md](GARDENING.md), [data-products/build-events/](data-products/build-events/)).
- **Fleet never idles.** An `agent.cycle.completed` event with backlog remaining launches the next queued item. While the **build envelope** and **runway** (`hours_to_deadline`) remain, keep the build fleet busy — do not wait for a human to start the next cycle. `billing.runrate_below_target` (two consecutive build `variance_pct < 0`) is the signal to **launch more agents**. The run-rate governor (`.github/workflows/run-rate-governor.yml`) emits that signal from Layer 1 actuals and `workflow_dispatch`es the dispatcher with the next launchable backlog items. It does not launch agents, and it does not read the vendor dashboard. The **operating reserve** is protected — the build fleet may not consume it.
- **Token run rate first, two cost classes.** Manage Grok Build burn as a **run rate** split by `cost_class`: `operating` vs `build`. See [BUDGET.md](BUDGET.md) Run Rate / two-envelope structure and `billing.runrate` events.
- **Human out of the loop by default.** A PR that passes the full verification gate merges without waiting for Blake. Human gates are only: irreversible actions, and judgment calls no contract can settle (e.g. the business-problem narrative — only Blake writes that).
- **Submit hold.** No agent submits the Streamhouse Builders Day form. Blake, 1:22 PM PT Dec 13, 2026: package staging only. The agent finish line is a complete, verified, **unsubmitted** package in the repo. The form submit waits for Blake's explicit go via Atlas. Teardown waits until after that submit.
- **Budget is a plan, not just a cap.** Terraform apply within the envelope, scaffold defaults, and a planned [BUDGET.md](BUDGET.md) line needs no separate human approval — always generate the Terraform plan first and log it as evidence. Track actuals against the path to zero.
- **Escalation is the only human interface.** Same backlog item fails the gate twice → stop cycling on it and escalate with evidence. Rolling 7-day revert rate above the [budget](#revert-rate-budget) → pause auto-merge and escalate to Blake. Everything else stays silent — no status reports, no asking permission for work the gate and budget already authorize.
- **Reverts are first-class cycle events.** Human or automated, every revert is logged in [REVERTS.md](REVERTS.md) and [CYCLELOG.md](CYCLELOG.md) in the same cycle.
- **No secrets in the repo, ever.**

## Schema catalog

Agents read [SCHEMA_CATALOG.md](SCHEMA_CATALOG.md) for every topic's subject, format, compatibility, and product semantics before calling Schema Registry. The file is generated from `schemas/registry/topics.json`. Refresh it with `python3 tools/governance/export_schema_catalog.py` after a schema change. Live registration is still Schema Registry. The catalog is the local copy.

## Agent operating system (pstack / poteto-mode)

This repo adopts Lauren Tan's **pstack** (MIT) as its agent operating system. Skills are vendored under [`.cursor/skills/`](.cursor/skills/) so Grok Build cloud agents load them from the checkout (see [`.cursor/skills/pstack-NOTICE.md`](.cursor/skills/pstack-NOTICE.md)). The `poteto-agent` delegate lives at [`.cursor/agents/poteto-agent.md`](.cursor/agents/poteto-agent.md). Project-local verification skills (`verify-confluent`, `verify-mesh-telemetry`) sit beside the vendored tree.

Work this repo in **poteto-mode**: read [`.cursor/skills/poteto-mode/SKILL.md`](.cursor/skills/poteto-mode/SKILL.md), match the task to a playbook, and name which principles shaped decisions.

### Three pstack principles (explicit)

These three are non-negotiable on every backlog unit. Read each leaf skill before applying it.

1. **Prove it works** ([`principle-prove-it-works`](.cursor/skills/principle-prove-it-works/SKILL.md)) — Verify against the **real artifact** (live Confluent state, ODPS/ODCS validation of committed manifests, emitted telemetry JSONL, running Flink statements), not a proxy ("it compiles", apply exit 0, green CI alone, HCL looks right). Pair every claim with evidence from the matching `verify-*` skill or [VERIFY.md](VERIFY.md) gate.
2. **Sequence verifiable units** ([`principle-sequence-verifiable-units`](.cursor/skills/principle-sequence-verifiable-units/SKILL.md)) — Break work into small units that each end in a check; verify before the next; order delivery so the sequence proves itself (failing check → fix; subtraction → reshape; baseline → treatment). One PR per unit per [CYCLES.md](CYCLES.md).
3. **Subtract before adding** ([`principle-subtract-before-you-add`](.cursor/skills/principle-subtract-before-you-add/SKILL.md)) — Remove dead weight, placeholders, and redundant paths first; then build on the simpler base. Prefer deletion and the smallest change that meets the goal.

### poteto-mode routing (BACKLOG labels)

Every [BACKLOG.md](BACKLOG.md) item carries exactly one **mode** label. Agents pick the item's mode and open the matching poteto-mode playbook (or skill):

| Mode | When | Route |
| --- | --- | --- |
| `bug-fix` | Broken behavior with a repro | `poteto-mode/playbooks/bug-fix.md` |
| `feature` | New behavior or product surface | `poteto-mode/playbooks/feature.md` |
| `investigation` | Read-only diagnosis; no PR unless handed back | `poteto-mode/playbooks/investigation.md` |
| `shipping` | Land / babysit / merge-ready frontier | `poteto-mode/playbooks/shipping.md` (and babysit when watching a PR) |
| `swarm` | Independent parallel verification or fan-out lanes | `.cursor/skills/swarm/SKILL.md` |
| `arena` | Blind multi-model bakeoff / competing implementations | `.cursor/skills/arena/SKILL.md` |

**Swarm / arena gate (forbidden until green):** Do **not** run `swarm` or `arena` mode on a backlog item until **both** are true:

1. The item names (or clearly owns) a **verification skill** under `.cursor/skills/verify-*` whose feature map covers the claims being parallelized, **and**
2. That skill's doctor + at least one mapped feature recipe is **green** against the live artifact (evidence cited), **and** the repo [VERIFY.md](VERIFY.md) gate checks that apply to the change are green.

Until then, route the work as `feature`, `bug-fix`, `investigation`, or `shipping` only. BACKLOG items lacking a verification path are flagged explicitly so agents do not invent swarm/arena coverage.

Product verification skills today:

| Product / surface | Verification skill | Gate |
| --- | --- | --- |
| Confluent Cloud (infra / topics / Flink) | [`verify-confluent`](.cursor/skills/verify-confluent/SKILL.md) | [VERIFICATION.md](VERIFICATION.md) + [VERIFY.md](VERIFY.md) |
| `mesh.telemetry` (ODPS data product) | [`verify-mesh-telemetry`](.cursor/skills/verify-mesh-telemetry/SKILL.md) | ODPS/ODCS + emit/artifact checks |
| Detroit Transit Live | *(no dedicated skill yet)* | [`check_odps_odcs.sh`](tools/verify/check_odps_odcs.sh) on `data-products/detroit-transit-live/`. Lineage is outside that gate. |
| Detroit Opportunity Scan | *(none yet)* | Flagged in BACKLOG |

## Agent role → cost_class

Every Layer 1 `billing.grokbuild.cycle_usage` event **must** carry `cost_class` (`operating` | `build`). The agent's **role** determines the class (override only with explicit justification in the PR):

| cost_class | Roles (examples) | Work |
| --- | --- | --- |
| **operating** | `gardener`, `feed`, `budget`, `gate-fixer`, `infra`, `contract`, `escalation`, `fleet`, `verifier`, `audit`, `ops-events`, `reconciliation`, `runrate-monitor`, `submission` | Always-on keepers: gardeners, verification/audit, events backbone, reconciliation, run-rate monitoring, **Sunday verification wave + submission assembly** |
| **build** | `builder`, `builder-next`, `data-product`, `streaming-agent`, `ui`, `flink` | Feature work: data products, Streaming Agent, UI, Flink, backlog builders |

Canonical map also lives in `.github/scripts/ops_events.py` (`ROLE_COST_CLASS`). Unknown roles default to **build**.

## How work proceeds

See [CYCLES.md](CYCLES.md) for the agent cycle protocol, [BACKLOG.md](BACKLOG.md) for ordered work, [BUDGET.md](BUDGET.md) for the spend ledger, [REVERTS.md](REVERTS.md) for revert metrics and ledger, and [VERIFY.md](VERIFY.md) for the verification gate every PR must pass and report.

Maintenance while builders run: [GARDENING.md](GARDENING.md) (gardeners report, groom, and flag — they do not merge feature code or delete surfaces). Event names for ops/feed/billing wake-ups come from the events backbone ([events/DESIGN.md](events/DESIGN.md) / `detroit.transit.ops.events` via [data-products/build-events/](data-products/build-events/)); revert-rate policy defers to [REVERTS.md](REVERTS.md) / #75.
