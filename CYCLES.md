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
4. In the PR description, record the [VERIFY.md](VERIFY.md) gate checks run and their results.
5. When the PR **passes the full verification gate**, it **merges automatically** — no Blake wait.
6. After merge: update [BACKLOG.md](BACKLOG.md), append one line to [CYCLELOG.md](CYCLELOG.md) (`date`, `unit`, `PR`, `gate result`), and spawn the next cycle.

## Human out of the loop (default)

Human gates are **only**:

- Spending money (Terraform apply)
- Irreversible actions
- Judgment calls no contract can settle (e.g. the business-problem narrative)

Everything else the gate authorizes proceeds without asking. No status reports.

## Escalation

If the **same backlog item fails the gate twice**, stop cycling on it and escalate to a human with the evidence. That is the only routine human interface.

## Hard stops

- Never apply Terraform.
- Never spend money.
- A builder never merges its own PR; a verifier-passed PR merges automatically.

## References

- Mission and principles: [STEERING.md](STEERING.md)
- Ordered work: [BACKLOG.md](BACKLOG.md)
- Gate: [VERIFY.md](VERIFY.md)
