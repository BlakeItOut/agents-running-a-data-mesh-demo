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
REVERT_RATE_BUDGET_ROLLING_7D = 0.10   # 10%
```

**Budget:** the **rolling 7-day revert rate** (reverted merges / total PR merge commits in the window) must stay at or below **10%**.

**Why 10%:** Seed history is **6.67%** lifetime (3/45) and **0%** in the current 7-day window ([REVERTS.md](REVERTS.md)). Under auto-merge, a few bad landings are expected; **10%** allows roughly one revert per ten merges before treating the loop as unsafe. At recent velocity (~19 merges / 7d), that is about **two** reverted merges in the window — enough signal to stop the bleed without freezing on a single incident. A tighter band (e.g. 5%) would halt the loop on noise; a looser band (15%+) would tolerate a broken auto-merge thrash through the contest deadline.

**Event-driven (not a daily job):** every merge emits the ledger fields [REVERTS.md](REVERTS.md) needs (`pr.merged` / canonical `github.pr.merged` payload). The rolling rate is recomputable at any moment from the ops event stream on `detroit.transit.ops.events` ([data-products/build-events/](data-products/build-events/)) **and** git history. The auto-revert path emits `revert.opened` / `revert.merged` (canonical `github.revert.*` in that product; CI also writes short names under `artifacts/build-events/` per [REVERTS.md](REVERTS.md)). Crossing the budget **in the same cycle** emits `cycle.escalated` / `agent.cycle.escalated` and **pauses auto-merge immediately** (disable auto-merge on open PRs + escalation issue) — no waiting for a human to notice a dashboard.

**When over budget (same cycle):**

1. Emit `cycle.escalated` (`reason=revert_rate_budget`) into the event stream.
2. **Pause auto-merge immediately** — `gh pr merge --disable-auto` on open PRs; open/keep an escalation issue labeled `auto-merge-paused` / `cycle-escalated` for Blake.
3. Resume auto-merge only after the rolling 7-day rate is **≤ 10%** again (or Blake explicitly re-authorizes and clears the pause).

**Automated revert on red main:** after a merge, verify-gate runs on `push` to `main`. If red, CI opens a revert PR for the identified offending landing (label `automated-revert`, body links the failing run) and emits `revert.opened`. Never force-push; never push the revert directly to `main`. Landing that PR emits `revert.merged`. If attribution is ambiguous, CI uses the safest tip-most landing only — see [REVERTS.md](REVERTS.md).

**Same-cycle logging:** every revert — human or automated — appends a row to [REVERTS.md](REVERTS.md) **and** a matching row to [CYCLELOG.md](CYCLELOG.md) in the **same cycle** (same date/unit context), in addition to the event emissions above. Missing either log is incomplete.

## Principles

- **Contracts first.** Every product is an ODPS v1.1.0 manifest with ODCS contracts on its ports, validated against Bitol's official schemas. A new product is a container. Copy `products/_template` and follow [CONTAINER.md](CONTAINER.md). The definition is [products/SPEC.md](products/SPEC.md).
- **Prove it works against the real artifact, not the diff.** Gate checks run on what lands in the tree.
- **Declared state ↔ actual state.** Terraform (declared) is always reconciled with Confluent CLI/MCP read-backs (actual).
- **Event-driven loop.** A merged PR spawns the next backlog cycle; a red gate wakes a fixer. No agent waits to be launched by hand once the loop is running. Gardeners/builders consume **events**, never clocks or dashboards ([GARDENING.md](GARDENING.md), [data-products/build-events/](data-products/build-events/)).
- **Fleet never idles.** An `agent.cycle.completed` event with backlog remaining launches the next queued item. While the **build envelope** and **runway** (`hours_to_deadline`) remain, keep the build fleet busy — do not wait for a human to start the next cycle. `billing.runrate_below_target` (two consecutive build `variance_pct < 0`) is the signal to **launch more agents**. The run-rate governor (`.github/workflows/run-rate-governor.yml`) emits that signal from Layer 1 actuals and `workflow_dispatch`es the dispatcher with the next launchable backlog items. It does not launch agents, and it does not read the vendor dashboard. The **operating reserve** is protected — the build fleet may not consume it.
- **Token run rate first, two cost classes.** Manage Grok Build burn as a **run rate** split by `cost_class`: `operating` vs `build`. See [BUDGET.md](BUDGET.md) Run Rate / two-envelope structure and `billing.runrate` events.
- **Human out of the loop by default.** A PR that passes the full verification gate merges without waiting for Blake. Human gates are only: irreversible actions, and judgment calls no contract can settle (e.g. the business-problem narrative — only Blake writes that).
- **Budget is a plan, not just a cap.** Terraform apply within the envelope, scaffold defaults, and a planned [BUDGET.md](BUDGET.md) line needs no separate human approval — always generate the Terraform plan first and log it as evidence. Track actuals against the path to zero.
- **Escalation is the only human interface.** Same backlog item fails the gate twice → stop cycling on it and escalate with evidence. Rolling 7-day revert rate above the [budget](#revert-rate-budget) → pause auto-merge and escalate to Blake. Everything else stays silent — no status reports, no asking permission for work the gate and budget already authorize.
- **Reverts are first-class cycle events.** Human or automated, every revert is logged in [REVERTS.md](REVERTS.md) and [CYCLELOG.md](CYCLELOG.md) in the same cycle.
- **No secrets in the repo, ever.**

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
| Detroit Transit Live | *(none yet — blocked on ODPS + skill)* | Flagged in BACKLOG |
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
