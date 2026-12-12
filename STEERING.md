# STEERING — Streamhouse Builders Day 2026

North star for this repo's Detroit public-data track: **prompt → data product**.

## Mission

A resident or planner describes a question in plain language and gets a governed, trustworthy data product built from Detroit's public data.

## Products (in order)

1. **Detroit Transit Live** — DDOT GTFS-Realtime spine enriched with static GTFS and the city portal's schools layer.
2. **Detroit Opportunity Scan** — composite that joins transit, schools, 311, demolitions, and land-bank data to rank the city's best strategic opportunities and run what-if scenarios.

## Principles

- **Contracts first.** Every product is an ODPS v1.1.0 manifest with ODCS contracts on its ports, validated against Bitol's official schemas.
- **Prove it works against the real artifact, not the diff.** Gate checks run on what lands in the tree.
- **Declared state ↔ actual state.** Terraform (declared) is always reconciled with Confluent CLI/MCP read-backs (actual).
- **Event-driven loop.** A merged PR spawns the next backlog cycle; a red gate wakes a fixer. No agent waits to be launched by hand once the loop is running.
- **Human out of the loop by default.** A PR that passes the full verification gate merges without waiting for Blake. Human gates are only: spending money (Terraform apply), irreversible actions, and judgment calls no contract can settle (e.g. the business-problem narrative — only Blake writes that).
- **Escalation is the only human interface.** Same backlog item fails the gate twice → stop cycling on it and escalate with evidence. Everything else stays silent — no status reports, no asking permission for work the gate already authorizes.
- **No secrets in the repo, ever.**

## How work proceeds

See [CYCLES.md](CYCLES.md) for the agent cycle protocol, [BACKLOG.md](BACKLOG.md) for ordered work, and [VERIFY.md](VERIFY.md) for the verification gate every PR must pass and report.
