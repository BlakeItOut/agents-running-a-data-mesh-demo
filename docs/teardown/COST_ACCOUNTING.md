# Final cost accounting draft — staged teardown

As-of **2026-12-14T01:42:00Z** (Sun Dec 13, 2026, 5:42 PM PST). The submission deadline is Sun Dec 13, 2026, 11:59 PM PST (`2026-12-14T07:59:00Z`). Destroy has **not** run. This draft does not close the ledger.

Envelope: **$400** Confluent Cloud credit ([BUDGET.md](../BUDGET.md), [STEERING.md](../STEERING.md)). Grok Build / agent token spend is outside this envelope.

## What "actual" means here

The Costs API was not called. This task does not touch live Confluent. There is no invoice total to put in an actuals column.

The BUDGET.md ledger is the only posted money table. Its amount cells are estimates the rows already describe. The numeric cells sum to **$2.00** (B3's forward estimate of $2, plus $0 posted for A3 and B2). B1's cell is not a number (`≤0.20` at the plan rate). Ledger arithmetic after those postings is **$398** remaining. That figure is not the credit balance.

The rate column below is a separate estimate. It uses the public rates already cited in BUDGET.md and the clocks below. It is not a Costs API actual.

| Clock | Instant (UTC) | Evidence |
| --- | --- | --- |
| Kafka cluster `lkc-81owqp7` and pool `lfcp-mvx85ox` first in state | 2026-12-12T03:13:42Z | Artifact `16594054749` (apply run `48923668433`, started 2026-12-12T03:11:45Z). Billing can have started up to about two minutes earlier, inside that run. |
| Stream Governance **ADVANCED** | 2026-12-13T14:36:00Z | BUDGET.md A3. Before that the package was Essentials, which the original plan priced at $0. |
| Lightning Table created | 2026-12-13T14:18:03Z | VERIFICATION.md RTCE read-back. |
| Staging clock | 2026-12-14T01:42:00Z | This draft. Resources were still up. |
| Deadline | 2026-12-14T07:59:00Z | Sun Dec 13, 2026 11:59 PM PST. |

## Allocation vs ledger vs rate estimate

| Line | Planned USD | Kind | Ledger amount USD | Rate estimate through staging clock | Costs API actual |
| --- | ---: | --- | --- | --- | --- |
| **A1.** Kafka Standard eCKU | 50.00 | ESTIMATE | no numeric ledger amount | 34.85 | not retrieved |
| **A2.** Kafka network + storage | 10.00 | ESTIMATE | no numeric ledger amount | unmeasured | not retrieved |
| **A3.** Stream Governance | 20.00 | ESTIMATE | 0.00 | 11.10 | not retrieved |
| **B1.** Flink SQL enrich / join jobs | 45.00 | ESTIMATE | no numeric ledger amount | unmeasured | not retrieved |
| **B2.** Streaming Agents (CFU) | 80.00 | CAPPED ALLOWANCE | 0.00 | unmeasured | not retrieved |
| **B3.** Lightning Tables (CCU + storage) | 40.00 | CAPPED ALLOWANCE | 2.00 | 1.20 | not retrieved |
| **C1.** Ingest-phase Kafka / publish burn | 35.00 | ESTIMATE | no numeric ledger amount | unmeasured | not retrieved |
| **C2.** Optional managed connectors | 25.00 | CAPPED ALLOWANCE | no numeric ledger amount | no connector resource in state; Cloud list unverified | not retrieved |
| **D1.** Demo / submission surge | 50.00 | CAPPED ALLOWANCE | no numeric ledger amount | unmeasured | not retrieved |
| **V1.** Rate-verification buffer | 20.00 | CAPPED ALLOWANCE | no numeric ledger amount | buffer; no rate-delta charge logged | not retrieved |
| **T1.** Teardown closeout | 25.00 | CAPPED ALLOWANCE | no numeric ledger amount | not consumed; destroy has not run | not retrieved |
| **Total** | **400.00** | | **2.00 posted** | **47.15 on A1+A3+B3 only** | **not retrieved** |

Planned sum check: 50.00 + 10.00 + 20.00 + 45.00 + 80.00 + 40.00 + 35.00 + 25.00 + 50.00 + 20.00 + 25.00 = **400.00**.

### Rate basis (ESTIMATE)

Assumptions, both from BUDGET.md, not from a meter read: **1 eCKU** on the Standard cluster (`max_ecku` in state is 10, which is the ceiling), and **1 CCU** on the Lightning Table.

| Line | Hours through staging clock | Rate | Estimate USD |
| --- | ---: | --- | ---: |
| A1 | 46.47 | $0.75 / eCKU-hour × 1 eCKU | 34.85 |
| A3 | 11.10 | $1 / hour ADVANCED | 11.10 |
| B3 | 11.40 | $0.105 / CCU-hour × 1 CCU | 1.20 |
| **A1+A3+B3** | | | **47.15** |

Same assumptions held through the deadline, priced on the full span and then rounded once (another 6.28 hours if nothing is destroyed): A1 **39.57**, A3 **17.38**, B3 **1.86**, together **58.81**. Each of those three stays inside its planned line (50, 20, and 40). The B3 ledger row of $2 was a forward estimate (~18 h × $0.105), not a charge that had already posted.

### Lines with no rate estimate

- **A2, B1, C1, D1.** No byte, CFU-hour, or surge meter was read. B1's ledger note (≤ $0.20) is a plan-rate ceiling for one verification pass, not the enrich job's weekend total. Pool `max_cfu` is 5 and the pool itself is $0; CFU is the bill.
- **B2.** Streaming Agent statements were RUNNING at the 2026-12-13T15:07:17Z read in SUBMISSION.md. CFU for `amazon.nova-micro` was not metered. The allowance is capped at $80. The ledger amount is $0 because no Costs API figure existed. Do not treat $0 as the burn.
- **C2.** State has no `confluent_connector`. SUBMISSION.md left the Cloud managed-connector list UNVERIFIED. This draft does not record C2 as $0.
- **Tableflow Iceberg.** Not applied. It is a separate root, `terraform/tableflow-iceberg/`, state artifact `terraform-state-tableflow`, not part of serial 150. Two topics at about $0.10 per topic-hour plus $0.04 per GB processed. That charge is not in the table above. S3 storage for the customer bucket bills the AWS account, outside this $400 envelope. See [tableflow-iceberg-inventory.md](tableflow-iceberg-inventory.md).
- **V1 and T1.** Not a burn. T1 stays available until destroy. Destroy has not run, so T1 is unspent.

Measured lines alone (47.15) are under the 80% mark ($320) and under the per-action cap ($80). That does **not** clear the 80% or 100% rules. Unmeasured CFU and network can still move the invoice. Nothing retrieved here shows the envelope is exhausted, and nothing retrieved here proves the credit remaining.

## Path to zero

| Checkpoint | Planned remaining | This draft |
| --- | ---: | --- |
| Opening | 400 | Credit not re-read |
| Submission (≤ 11:59 PM Sun) | 25 | Form is not filed (SUBMISSION.md). T1 not released. |
| Post-submission teardown | 0 | **Not reached.** Destroy has not run. Do not append a remaining=0 row yet. |

After Atlas runs the gated destroy and a later Costs API (or console) total exists:

1. Append one ledger row for the final Confluent burn, citing that source.
2. If the credit left is above zero, note the underspend in CYCLELOG.md.
3. Append the closing row with **remaining = 0**. BUDGET.md closes the plan at zero whether the credit was consumed or released. That row means no further project spend is authorized. It does not mean the invoice equalled $400.

Until those reads exist, the closing row stays in this draft and out of the ledger.

## This action

Staging the plan spends **$0** of Confluent credit. No ledger row was added to BUDGET.md, because a remaining balance copied from the $398 arithmetic would be reported as if it were the credit balance.
