# CYCLES — agent cycle protocol

How agents take work from this repo's steering core.

## Event-driven loop

Once the loop is running, nothing waits for a human launch:

- A **merged PR** spawns the next backlog cycle.
- A **red gate** wakes a fixer on that unit.
- No polling. No hand-started agents between cycles.

## One cycle

1. Pull the top **unblocked** item from [BACKLOG.md](BACKLOG.md).
2. Work in the **smallest verifiable unit**.
3. Open **one PR per unit** (a builder never merges its own PR).
4. In the PR description, record the [VERIFY.md](VERIFY.md) gate checks run and their results, and (additively) **Token accounting** fields when known: `tokens_in`, `tokens_out`, `model`, `est_cost_usd` (see [OBSERVABILITY.md](OBSERVABILITY.md)).
5. When the PR **passes the full verification gate**, it **merges automatically** — no Blake wait.
6. After merge: update [BACKLOG.md](BACKLOG.md), append one line to [CYCLELOG.md](CYCLELOG.md) (`date`, `unit`, `PR`, `gate result`, plus optional token columns), emit Layer 1 `billing.grokbuild.cycle_usage` (+ `billing.runrate`), and spawn the next cycle. Per STEERING.md: **`agent.cycle.completed` with backlog remaining launches the next queued item** — the fleet never idles while reservoir and runway remain.

## Human out of the loop (default)

Human gates are **only**:

- Irreversible actions
- Judgment calls no contract can settle (e.g. the business-problem narrative)

Spend and Terraform apply follow the [budget policy](BUDGET.md) — not a human gate — when inside the envelope and PR #33 scaffold defaults. Everything else the gate authorizes proceeds without asking. No status reports.

## Spend in a cycle

Before any spend: read [BUDGET.md](BUDGET.md). Confirm the charge maps to a **planned line**, is eligible, on the critical path, and under the 20% per-action cap (see [STEERING.md](STEERING.md)). Unplanned spend needs a plan-amendment PR first.

For Terraform: always `plan` first and log the plan as evidence; then `apply` only if still within policy. After spend (or teardown): append a ledger line to [BUDGET.md](BUDGET.md).

At each budget checkpoint: compare actual cumulative burn to the planned path. Ahead of plan by >20% → escalate with variance explained. Underspend → note in [CYCLELOG.md](CYCLELOG.md). At 80% burned → escalate with a status summary. At 100% → hard stop, no further spend, escalate.

After submission is in: tear down billable resources that are no longer needed, log the teardown, and close the ledger at remaining **0**.

## Red main → automated revert

After a merge lands, verify-gate also runs on `push` to `main`. If that run fails, CI opens an `automated-revert` PR for the offending landing (see [REVERTS.md](REVERTS.md)) — never a force-push or a direct push to `main`. Fixer agents treat that PR as the next unit: land it through the normal gate, then log the revert.

## Escalation

If the **same backlog item fails the gate twice**, stop cycling on it and escalate to a human with the evidence. That is the only routine human interface (alongside budget thresholds, **revert-rate budget**, and out-of-scope spend).

If the **rolling 7-day revert rate** exceeds **1%** ([STEERING.md](STEERING.md)), the merge sweep emits `github.merge.paused` and `agent.cycle.escalated` and **pauses auto-merge in that same cycle** (no dashboard wait). Everything escalates to Blake until the rate recovers or Blake adds `auto-merge-reauthorized`.

## Hard stops

- Never spend outside the envelope, scaffold defaults, value test, or per-action cap — escalate instead.
- At 100% envelope burned: no further spend; escalate.
- Rolling 7-day revert rate **> 1%**: auto-merge paused; escalate to Blake.
- A builder never merges its own PR; a verifier-passed PR merges automatically (unless auto-merge is paused for revert-rate).

## Gardening (maintenance)

Always-on hygiene cycles (stale PRs, CYCLELOG compression, doc-drift, backlog grooming, maturity re-check, feed freshness, dead-surface flags) live in [GARDENING.md](GARDENING.md). Gardeners never merge feature code and never delete history or cloud resources — they report, groom, and flag. Latest sweep: [GARDENING_SWEEP_1.md](GARDENING_SWEEP_1.md).

## References

- Mission and principles: [STEERING.md](STEERING.md)
- Ordered work: [BACKLOG.md](BACKLOG.md)
- Spend ledger: [BUDGET.md](BUDGET.md)
- Revert metrics / ledger: [REVERTS.md](REVERTS.md)
- Gate: [VERIFY.md](VERIFY.md)
- Gardening force: [GARDENING.md](GARDENING.md)
