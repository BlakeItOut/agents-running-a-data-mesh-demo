# BUDGET — spend envelope burn-down

Pre-authorized envelope: see `ENVELOPE_USD` in [STEERING.md](STEERING.md). Valid through **Sun Dec 13, 2026 11:59 PM PST**.

## Policy (short)

| Rule | Action |
| --- | --- |
| Eligible | Confluent Cloud for this project only; PR #33 scaffold defaults (Standard cluster, Flink pool ≤ 5 CFU, AWS us-east-1). Else escalate. |
| Value test | Must serve a critical-path [BACKLOG.md](BACKLOG.md) item. No speculative spend. |
| Per-action cap | > 20% of envelope → escalate, do not proceed. |
| Terraform | Always `plan` first; log plan as evidence; `apply` within policy needs no separate human approval. |
| 80% burned | Escalate with a status summary; continue only if still authorized. |
| 100% burned | Hard stop — no further spend; escalate. |
| After submission | Tear down billable resources no longer needed; log teardown here. |

## Before / after every spend

1. **Before:** read remaining balance below.
2. **After:** append one ledger row (`date`, backlog item, action, amount USD, remaining balance).

## Ledger

| date | backlog item | action | amount USD | remaining |
| --- | --- | --- | --- | --- |
| _(none yet — envelope amount TBD)_ | | | | |
