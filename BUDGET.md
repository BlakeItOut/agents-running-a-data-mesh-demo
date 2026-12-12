# BUDGET — planned burn-down to zero

Pre-authorized envelope: `ENVELOPE_USD = 400` in [STEERING.md](STEERING.md). Valid through **Sun Dec 13, 2026 11:59 PM PST**.

**Opening balance:** the Confluent Cloud account's **$400 credit**. Spend is against that credit only. Any spend beyond the credit (charges to a payment method) is out of scope and escalates.

This file is the **spend plan**. Caps alone are not enough — every dollar is allocated below; actuals are logged against the plan; the path ends at zero.

## Planned allocation (sums to $400)

No unallocated slush. Unplanned spend needs a **plan amendment PR** through the [VERIFY.md](VERIFY.md) gate before money moves.

| Line | Planned USD | BACKLOG | Window (PST) | Notes |
| --- | ---: | --- | --- | --- |
| A. Cluster baseline | 240 | #7 (enables #2–#6) | Fri–Sun | Standard cluster, AWS us-east-1 |
| B. Flink compute pool | 80 | #5 (Transit Live / join path) | Sat–Sun | Max 5 CFU |
| C. Ingest-phase run costs | 50 | #2, #3, #4 | Sat | Topics / throughput for GTFS-RT, ArcGIS dims, Open311 |
| D. Product / demo-phase run costs | 30 | #5, #6 | Sun pre-submission | Contracts wiring + UI/demo readiness against live streams |
| **Total** | **400** | | | |

## Path to zero (planned remaining)

| Checkpoint | Planned remaining USD | Planned cumulative burn |
| --- | ---: | ---: |
| Opening | 400 | 0 |
| Fri EOD | 280 | 120 |
| Sat EOD | 100 | 300 |
| Sun pre-submission | 20 | 380 |
| Post-submission teardown | **0** | 400 |

After submission: tear down billable resources that are no longer needed. The final ledger line closes the budget at **literal zero**.

## Policy (short)

| Rule | Action |
| --- | --- |
| Eligible | Confluent Cloud for this project only; PR #33 scaffold defaults (Standard cluster, Flink pool ≤ 5 CFU, AWS us-east-1). Else escalate. |
| Credit only | Burn account credit. Payment-method charges → escalate. |
| On-plan only | Spend must charge a planned line above (or an amended plan merged via PR). |
| Value test | Must serve a critical-path [BACKLOG.md](BACKLOG.md) item. No speculative spend. |
| Per-action cap | > 20% of envelope (**$80**) → escalate, do not proceed. |
| Terraform | Always `plan` first; log plan as evidence; `apply` within policy needs no separate human approval. |
| Variance (over) | At a checkpoint, actual cumulative burn **> 120% of planned cumulative burn** → escalate with variance explained. |
| Variance (under) | Underspend vs plan at a checkpoint → note in [CYCLELOG.md](CYCLELOG.md) (usually a slipped step). |
| 80% burned (**$320**) | Escalate with a status summary; continue only if still authorized. |
| 100% burned (**$400**) | Hard stop — no further spend; escalate. |
| End state | Teardown → remaining **0**; final ledger line closes the budget. |

## Before / after every spend

1. **Before:** confirm the charge maps to a planned line; read remaining balance below.
2. **After:** append one ledger row (`date`, backlog item, plan line, action, amount USD, remaining balance). Compare to the path-to-zero checkpoint when one is hit.

## Ledger

| date | backlog item | plan line | action | amount USD | remaining |
| --- | --- | --- | --- | ---: | ---: |
| 2026-12-12 | — | — | opening balance (account credit) | 0 | 400 |
