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

Single pre-authorized spend envelope: **$400 against the Confluent Cloud account credit**, through the submission deadline **Sun Dec 13, 2026 11:59 PM PST**. Rules live in [BUDGET.md](BUDGET.md).

**Eligible spend:** Confluent Cloud for this project only, within Terraform scaffold defaults from PR #33 (Standard cluster, Flink compute pool max 5 CFU, AWS us-east-1). Outside that scope → escalate.

**Value test:** Spend only when it serves a [BACKLOG.md](BACKLOG.md) item on the critical path to submission. No speculative or nice-to-have resources.

**Per-action cap:** A single action costing more than **20% of the envelope ($80)** escalates instead of proceeding.

## Principles

- **Contracts first.** Every product is an ODPS v1.1.0 manifest with ODCS contracts on its ports, validated against Bitol's official schemas.
- **Prove it works against the real artifact, not the diff.** Gate checks run on what lands in the tree.
- **Declared state ↔ actual state.** Terraform (declared) is always reconciled with Confluent CLI/MCP read-backs (actual).
- **Event-driven loop.** A merged PR spawns the next backlog cycle; a red gate wakes a fixer. No agent waits to be launched by hand once the loop is running.
- **Human out of the loop by default.** A PR that passes the full verification gate merges without waiting for Blake. Human gates are only: irreversible actions, and judgment calls no contract can settle (e.g. the business-problem narrative — only Blake writes that).
- **Budget policy, not a spend ban.** Terraform apply within the envelope and scaffold defaults needs no separate human approval — always generate the plan first and log it as evidence. Track burn in [BUDGET.md](BUDGET.md).
- **Escalation is the only human interface.** Same backlog item fails the gate twice → stop cycling on it and escalate with evidence. Everything else stays silent — no status reports, no asking permission for work the gate and budget already authorize.
- **No secrets in the repo, ever.**

## How work proceeds

See [CYCLES.md](CYCLES.md) for the agent cycle protocol, [BACKLOG.md](BACKLOG.md) for ordered work, [BUDGET.md](BUDGET.md) for the spend ledger, and [VERIFY.md](VERIFY.md) for the verification gate every PR must pass and report.
