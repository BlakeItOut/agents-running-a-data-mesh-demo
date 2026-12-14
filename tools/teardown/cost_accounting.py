#!/usr/bin/env python3
"""Draft Confluent credit accounting for the staged teardown.

Rates and the allocation come from BUDGET.md. Hours come from the first
state artifact that recorded each id, and from the staging clock
2026-12-14T01:42:00Z. This module does not call the Costs API. Nothing here
is an invoice.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

AS_OF = datetime(2026, 12, 14, 1, 42, tzinfo=timezone.utc)
DEADLINE = datetime(2026, 12, 14, 7, 59, tzinfo=timezone.utc)  # Sun Dec 13, 2026 11:59 PM PST
CLUSTER_FIRST_STATE = datetime(2026, 12, 12, 3, 13, 42, tzinfo=timezone.utc)
ADVANCED_SINCE = datetime(2026, 12, 13, 14, 36, tzinfo=timezone.utc)
RTCE_CREATED = datetime(2026, 12, 13, 14, 18, 3, tzinfo=timezone.utc)

ENVELOPE = Decimal("400")
ECKU_RATE = Decimal("0.75")
GOVERNANCE_RATE = Decimal("1")
CCU_RATE = Decimal("0.105")
ASSUMED_ECKU = Decimal("1")
ASSUMED_CCU = Decimal("1")

# Planned allocation. Sum is the envelope. Kinds match BUDGET.md.
ALLOCATION = (
    ("A1", "Kafka Standard eCKU", Decimal("50"), "ESTIMATE"),
    ("A2", "Kafka network + storage", Decimal("10"), "ESTIMATE"),
    ("A3", "Stream Governance", Decimal("20"), "ESTIMATE"),
    ("B1", "Flink SQL enrich / join jobs", Decimal("45"), "ESTIMATE"),
    ("B2", "Streaming Agents (CFU)", Decimal("80"), "CAPPED ALLOWANCE"),
    ("B3", "Lightning Tables (CCU + storage)", Decimal("40"), "CAPPED ALLOWANCE"),
    ("C1", "Ingest-phase Kafka / publish burn", Decimal("35"), "ESTIMATE"),
    ("C2", "Optional managed connectors", Decimal("25"), "CAPPED ALLOWANCE"),
    ("D1", "Demo / submission surge", Decimal("50"), "CAPPED ALLOWANCE"),
    ("V1", "Rate-verification buffer", Decimal("20"), "CAPPED ALLOWANCE"),
    ("T1", "Teardown closeout", Decimal("25"), "CAPPED ALLOWANCE"),
)

# Amount column as written in the BUDGET.md ledger. None means the cell is not a number.
LEDGER_AMOUNT = {
    "A3": Decimal("0"),
    "B2": Decimal("0"),
    "B3": Decimal("2"),
}


def hours_between(start: datetime, end: datetime) -> Decimal:
    delta = end - start
    seconds = delta.days * 86400 + delta.seconds
    return Decimal(seconds) / Decimal(3600)


def usd(hours: Decimal, rate: Decimal, units: Decimal = Decimal("1")) -> Decimal:
    return (hours * rate * units).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def figures(as_of: datetime = AS_OF) -> dict[str, Decimal]:
    cluster_hours = hours_between(CLUSTER_FIRST_STATE, as_of)
    advanced_hours = hours_between(ADVANCED_SINCE, as_of)
    rtce_hours = hours_between(RTCE_CREATED, as_of)
    hold_hours = hours_between(as_of, DEADLINE)
    a1 = usd(cluster_hours, ECKU_RATE, ASSUMED_ECKU)
    a3 = usd(advanced_hours, GOVERNANCE_RATE)
    b3 = usd(rtce_hours, CCU_RATE, ASSUMED_CCU)
    a1_deadline = usd(cluster_hours + hold_hours, ECKU_RATE, ASSUMED_ECKU)
    a3_deadline = usd(advanced_hours + hold_hours, GOVERNANCE_RATE)
    b3_deadline = usd(rtce_hours + hold_hours, CCU_RATE, ASSUMED_CCU)
    return {
        "cluster_hours": cluster_hours,
        "advanced_hours": advanced_hours,
        "rtce_hours": rtce_hours,
        "hold_hours": hold_hours,
        "a1": a1,
        "a3": a3,
        "b3": b3,
        "measured": a1 + a3 + b3,
        "a1_deadline": a1_deadline,
        "a3_deadline": a3_deadline,
        "b3_deadline": b3_deadline,
        "measured_deadline": a1_deadline + a3_deadline + b3_deadline,
        "ledger_posted": sum(LEDGER_AMOUNT.values(), Decimal("0")),
        "planned": sum((row[2] for row in ALLOCATION), Decimal("0")),
    }


def _money(value: Decimal) -> str:
    return f"{value:.2f}"


def _hours(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"


def estimate_cell(line: str, fig: dict[str, Decimal]) -> str:
    if line == "A1":
        return _money(fig["a1"])
    if line == "A3":
        return _money(fig["a3"])
    if line == "B3":
        return _money(fig["b3"])
    if line == "C2":
        return "no connector resource in state; Cloud list unverified"
    if line == "T1":
        return "not consumed; destroy has not run"
    if line == "V1":
        return "buffer; no rate-delta charge logged"
    return "unmeasured"


def ledger_cell(line: str) -> str:
    if line not in LEDGER_AMOUNT:
        return "no numeric ledger amount"
    return _money(LEDGER_AMOUNT[line])


def render_markdown() -> str:
    fig = figures()
    rows = []
    for line, label, planned, kind in ALLOCATION:
        rows.append(
            "| "
            + " | ".join(
                [
                    f"**{line}.** {label}",
                    _money(planned),
                    kind,
                    ledger_cell(line),
                    estimate_cell(line, fig),
                    "not retrieved",
                ]
            )
            + " |"
        )
    table = "\n".join(rows)
    measured = _money(fig["measured"])
    measured_deadline = _money(fig["measured_deadline"])
    return f"""# Final cost accounting draft — staged teardown

As-of **2026-12-14T01:42:00Z** (Sun Dec 13, 2026, 5:42 PM PST). The submission deadline is Sun Dec 13, 2026, 11:59 PM PST (`{DEADLINE.strftime("%Y-%m-%dT%H:%M:%SZ")}`). Destroy has **not** run. This draft does not close the ledger.

Envelope: **$400** Confluent Cloud credit ([BUDGET.md](../BUDGET.md), [STEERING.md](../STEERING.md)). Grok Build / agent token spend is outside this envelope.

## What "actual" means here

The Costs API was not called. This task does not touch live Confluent. There is no invoice total to put in an actuals column.

The BUDGET.md ledger is the only posted money table. Its amount cells are estimates the rows already describe. The numeric cells sum to **${_money(fig["ledger_posted"])}** (B3's forward estimate of $2, plus $0 posted for A3 and B2). B1's cell is not a number (`≤0.20` at the plan rate). Ledger arithmetic after those postings is **$398** remaining. That figure is not the credit balance.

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
{table}
| **Total** | **{_money(fig["planned"])}** | | **{_money(fig["ledger_posted"])} posted** | **{measured} on A1+A3+B3 only** | **not retrieved** |

Planned sum check: {' + '.join(_money(row[2]) for row in ALLOCATION)} = **{_money(fig["planned"])}**.

### Rate basis (ESTIMATE)

Assumptions, both from BUDGET.md, not from a meter read: **1 eCKU** on the Standard cluster (`max_ecku` in state is 10, which is the ceiling), and **1 CCU** on the Lightning Table.

| Line | Hours through staging clock | Rate | Estimate USD |
| --- | ---: | --- | ---: |
| A1 | {_hours(fig["cluster_hours"])} | $0.75 / eCKU-hour × 1 eCKU | {_money(fig["a1"])} |
| A3 | {_hours(fig["advanced_hours"])} | $1 / hour ADVANCED | {_money(fig["a3"])} |
| B3 | {_hours(fig["rtce_hours"])} | $0.105 / CCU-hour × 1 CCU | {_money(fig["b3"])} |
| **A1+A3+B3** | | | **{measured}** |

Same assumptions held through the deadline, priced on the full span and then rounded once (another {_hours(fig["hold_hours"])} hours if nothing is destroyed): A1 **{_money(fig["a1_deadline"])}**, A3 **{_money(fig["a3_deadline"])}**, B3 **{_money(fig["b3_deadline"])}**, together **{measured_deadline}**. Each of those three stays inside its planned line (50, 20, and 40). The B3 ledger row of $2 was a forward estimate (~18 h × $0.105), not a charge that had already posted.

### Lines with no rate estimate

- **A2, B1, C1, D1.** No byte, CFU-hour, or surge meter was read. B1's ledger note (≤ $0.20) is a plan-rate ceiling for one verification pass, not the enrich job's weekend total. Pool `max_cfu` is 5 and the pool itself is $0; CFU is the bill.
- **B2.** Streaming Agent statements were RUNNING at the 2026-12-13T15:07:17Z read in SUBMISSION.md. CFU for `amazon.nova-micro` was not metered. The allowance is capped at $80. The ledger amount is $0 because no Costs API figure existed. Do not treat $0 as the burn.
- **C2.** State has no `confluent_connector`. SUBMISSION.md left the Cloud managed-connector list UNVERIFIED. This draft does not record C2 as $0.
- **Tableflow Iceberg.** Not applied. It is a separate root, `terraform/tableflow-iceberg/`, state artifact `terraform-state-tableflow`, not part of serial 150. Two topics at about $0.10 per topic-hour plus $0.04 per GB processed. That charge is not in the table above. S3 storage for the customer bucket bills the AWS account, outside this $400 envelope. See [tableflow-iceberg-inventory.md](tableflow-iceberg-inventory.md).
- **V1 and T1.** Not a burn. T1 stays available until destroy. Destroy has not run, so T1 is unspent.

Measured lines alone ({measured}) are under the 80% mark ($320) and under the per-action cap ($80). That does **not** clear the 80% or 100% rules. Unmeasured CFU and network can still move the invoice. Nothing retrieved here shows the envelope is exhausted, and nothing retrieved here proves the credit remaining.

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
"""


def main() -> int:
    print(render_markdown(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
