# BUDGET — spend envelope burn-down

Pre-authorized envelope: `ENVELOPE_USD = 400` in [STEERING.md](STEERING.md). Valid through **Sun Dec 13, 2026 11:59 PM PST**.

**Opening balance:** the Confluent Cloud account's **$400 credit**. Spend is against that credit only. Any spend beyond the credit (charges to a payment method) is out of scope and escalates.

## Policy (short)

| Rule | Action |
| --- | --- |
| Eligible | Confluent Cloud for this project only; PR #33 scaffold defaults (Standard cluster, Flink pool ≤ 5 CFU, AWS us-east-1). Else escalate. |
| Credit only | Burn account credit. Payment-method charges → escalate. |
| Value test | Must serve a critical-path [BACKLOG.md](BACKLOG.md) item. No speculative spend. |
| Per-action cap | > 20% of envelope (**$80**) → escalate, do not proceed. |
| Terraform | Always `plan` first; log plan as evidence; `apply` within policy needs no separate human approval. |
| 80% burned (**$320**) | Escalate with a status summary; continue only if still authorized. |
| 100% burned (**$400**) | Hard stop — no further spend; escalate. |
| After submission | Tear down billable resources no longer needed; log teardown here. |

## Before / after every spend

1. **Before:** read remaining balance below.
2. **After:** append one ledger row (`date`, backlog item, action, amount USD, remaining balance).

## Ledger

| date | backlog item | action | amount USD | remaining |
| --- | --- | --- | --- | --- |
| 2026-12-12 | — | opening balance (account credit) | 0 | 400 |
