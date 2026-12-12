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
6. After merge: update [BACKLOG.md](BACKLOG.md), append one line to [CYCLELOG.md](CYCLELOG.md) (`date`, `unit`, `PR`, `gate result`, plus optional token columns), and spawn the next cycle.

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

## Escalation

If the **same backlog item fails the gate twice**, stop cycling on it and escalate to a human with the evidence. That is the only routine human interface (alongside budget thresholds and out-of-scope spend).

## Hard stops

- Never spend outside the envelope, scaffold defaults, value test, or per-action cap — escalate instead.
- At 100% envelope burned: no further spend; escalate.
- A builder never merges its own PR; a verifier-passed PR merges automatically.

## References

- Mission and principles: [STEERING.md](STEERING.md)
- Ordered work: [BACKLOG.md](BACKLOG.md)
- Spend ledger: [BUDGET.md](BUDGET.md)
- Gate: [VERIFY.md](VERIFY.md)
