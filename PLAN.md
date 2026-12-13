# PLAN — Streamhouse Builders Day 2026

Build plan from **now** (open PRs #32–#35, fresh Confluent Cloud + $400 credit) to a **submitted** entry by **Sun Dec 13, 2026 11:59 PM PST**.

North star: [STEERING.md](STEERING.md) — **Detroit Transit Live** first, **Detroit Opportunity Scan** on top. Contracts first. Prove it works. Cycle protocol: [CYCLES.md](CYCLES.md). Spend plan: [BUDGET.md](BUDGET.md). Gate: [VERIFY.md](VERIFY.md).

## Current state

| Piece | Status |
| --- | --- |
| #32 DATA_SOURCES.md | Open — DDOT/QLINE GTFS-RT keyless; Open311 agency 507; portal schools + stops; SMART excluded |
| #33 Confluent platform | Open — Terraform scaffold (env, Standard cluster, Flink ≤5 CFU, us-east-1, four Detroit topics); MCP + skills |
| #34 data-products/ | Open — ODPS/ODCS templates + example with PLACEHOLDER feed URLs |
| #35 steering core | Open — STEERING, CYCLES, BACKLOG, BUDGET, VERIFY |
| Confluent Cloud | Fresh account, `$400` credit, envelope through deadline |
| Code | No live pollers, no Flink jobs, no Streaming Agent, no UI yet |

## Human gates (Blake only)

1. **Ignition:** merge PRs **#32–#35**.
2. **Business-problem paragraph** on the competition form — Blake writes it; AI use there is disqualifying.
3. Irreversible / out-of-envelope / judgment calls per [STEERING.md](STEERING.md). Everything else auto-merges when the gate is green.

## Scope ladder

### Must-have (valid submission)

- Public repo link with working Detroit Transit Live path
- Confluent Cloud: cluster + topics via Terraform; spend inside envelope
- DDOT GTFS-RT → Kafka (vehicles at minimum)
- Flink enrichment join (vehicles × stops and/or schools)
- **Streaming Agent and/or Lightning Tables** on the enriched stream (competition requirement)
- ODPS + ODCS for Transit Live with **real** DDOT endpoints (no placeholders)
- One-screen UI: live map, current-state board, opportunity feed, prompt bar (can be thin if live)
- Submission package: Stream Lineage screenshot link, connector list, pasted Flink query, pasted schema
- Blake’s business-problem paragraph

### Should-have

- Trip updates + alerts ingest
- Schools + bus-stops dimension topics from portal ArcGIS
- Opportunity Scan v1: transit × schools composite join + ranked feed in UI
- QLINE GTFS-RT as second agency on the same spine
- Open311 (agency 507) poller wired for civic context

### Could-have

- Demolitions / land-bank layers in Opportunity Scan
- Prompt bar driving a real “prompt → product” agent path (beyond demo copy)
- Lightning Tables materializations beyond the minimum agent/table proof
- SeeClickFix + demolitions what-if scenarios in UI

### Cut first under time pressure

1. Could-have layers (demolitions, land-bank, fancy prompt→product)
2. QLINE second agency
3. Open311 / Opportunity Scan depth — keep Transit Live green
4. UI polish — keep four regions; mock non-critical panels
5. Alerts/trips — keep **vehicles** streaming
6. Never cut: Terraform cluster, DDOT vehicles, one Flink join, Streaming Agent or Lightning Table proof, ODPS/ODCS, submission artifacts, Blake’s paragraph

---

## Parallel lanes

After ignition, three lanes can run until they need the cluster or each other’s topics:

| Lane | Work | Needs cluster? | Blocks |
| --- | --- | --- | --- |
| **A — Platform** | Terraform plan → apply; reconcile CLI/MCP | Yes (is the apply) | Ingest to Kafka, Flink, Agent |
| **B — Contracts + UI** | Real ODPS/ODCS; UI scaffold on mocks | No | Submission copy; demo polish |
| **C — Ingest code** | GTFS-RT poller + ArcGIS dim loaders (local/decode first) | No for decode; Yes to publish | Flink joins |

**Do not parallelize past merge conflicts on the same paths.** One PR per verifiable unit ([CYCLES.md](CYCLES.md)).

---

## Cycles

Each cycle: **goal → inputs → gate checks → next trigger**. Green gate → auto-merge → spawn next. Same item fails gate twice → escalate.

### C0 — Ignition (HUMAN)

| | |
| --- | --- |
| **Goal** | Land #32–#35 on `main`. Loop can start. |
| **Inputs** | Open PRs #32, #33, #34, #35; Blake merge. |
| **Gate** | Each PR’s own checks already reported; Blake merges. |
| **Next** | All four merged → spawn **C1** and open lanes **B** / **C** (C2–C3 code without apply). |

### C1 — Confluent standup

| | |
| --- | --- |
| **Goal** | Live env + Standard cluster + Flink pool (≤5 CFU) + four Detroit topics in us-east-1. |
| **Inputs** | Merged #33 Terraform; Cloud API keys in env (not repo); [BUDGET.md](BUDGET.md) line A (and B when pool starts). |
| **Gate** | `terraform plan` logged as evidence → `apply` within policy; `terraform validate`; CLI/MCP read-back matches declared topics/cluster; ledger row in BUDGET.md. |
| **Next** | Declared ↔ actual match → unblock Kafka publish in **C2** / **C3**; spawn **C4** when raw + dims exist. |

Spend: plan first; per-action cap $80; stay on planned path-to-zero.

### C2 — DDOT GTFS-RT ingest

| | |
| --- | --- |
| **Goal** | Poll DDOT vehicles (then trips/alerts) → decode protobuf → `detroit.transit.raw.vehicle_positions` (+ alerts topic as ready). |
| **Inputs** | [DATA_SOURCES.md](DATA_SOURCES.md) endpoints; topics from C1; VERIFY feed liveness. |
| **Gate** | `tools/verify` DDOT feeds PASS; messages visible on raw topic (CLI/MCP); no secrets in repo. |
| **Next** | Raw vehicles flowing → **C4** unblocked (with C3 dims if present; vehicles-only join OK if dims late). |

**Parallel with C3** after C1 (or decode-only before C1).

### C3 — Portal dimension loads

| | |
| --- | --- |
| **Goal** | Load Detroit Educational Institutions (schools) and DDOT bus stops from city ArcGIS into Kafka (SCD / compacted or refresh topics as designed). |
| **Inputs** | DATA_SOURCES portal layers; cluster from C1. |
| **Gate** | Sample records in dim topics; schema registered or documented; terraform validate if new topics added. |
| **Next** | Dims available → **C4** enrichment can join schools/stops. |

**Parallel with C2.**

### C4 — Flink enrichment joins

| | |
| --- | --- |
| **Goal** | Flink SQL job(s): raw vehicles ⋉ stops and/or schools → `detroit.transit.enriched.vehicle_positions`. Keep the pasted query for submission. |
| **Inputs** | C2 raw stream; C3 dims (or stops-only / geo-bucket fallback); Flink pool from C1; budget line B. |
| **Gate** | Job running; enriched topic has rows; query saved for form; ODPS/ODCS still validate if touched. |
| **Next** | Enriched stream live → **C5** and harden **C6**. |

### C5 — Streaming Agent (and/or Lightning Tables)

| | |
| --- | --- |
| **Goal** | Prove competition requirement: Streaming Agent over enriched stream and/or Lightning Table materialization. Prefer Agent on enriched positions answering “where / what’s late / near schools.” |
| **Inputs** | Enriched topic; Confluent Streaming Agents skill; contracts from lane B. |
| **Gate** | Agent or Lightning Table demonstrably bound to enriched data; no secrets committed; budget line D if demo-phase burn. |
| **Next** | Agent/table proof → **C6** can drop mocks; **C7** can consume scores. |

### C6 — One-screen UI

| | |
| --- | --- |
| **Goal** | Single screen: live map, current-state board, opportunity feed, prompt bar. |
| **Inputs** | Early: mocks (lane B, parallel with C1–C3). Late: wire map to enriched/agent outputs. |
| **Gate** | Page loads desktop + mobile; four regions present; live path preferred, mocks labeled if not. |
| **Next** | Live map + board → demo-ready for Transit Live; opportunity feed waits on **C7** or shows placeholder ranks. |

**Scaffold parallel from C0 merge; wire-up after C4/C5.**

### C7 — Opportunity Scan composite

| | |
| --- | --- |
| **Goal** | Join transit × schools into ranked opportunities; add Open311 (and demolitions) only if time. |
| **Inputs** | Enriched transit; schools dim; optional Open311 poller (BACKLOG); ODPS for composite product. |
| **Gate** | Composite topic or table with ranked rows; ODPS/ODCS PASS; UI feed shows real ranks or clearly scoped subset. |
| **Next** | Enough for narrative → **C8**. If slipping, **cut C7 depth** and go to C8 with Transit Live only + thin opportunity panel. |

### C8 — Submission package

| | |
| --- | --- |
| **Goal** | Form-ready artifacts staged in the repo. Do not submit the form. |
| **Inputs** | Public repo URL; Stream Lineage screenshot (hosted link); connector list; Flink query paste; schema paste; Blake’s business-problem paragraph. |
| **Gate** | Checklist complete in repo (e.g. `docs/submission/` or PR description); VERIFY all applicable PASS; BUDGET ledger current; package **unsubmitted**. Post-submit teardown stays scheduled and does not run until Blake has submitted. |
| **Next** | Stop. The finish line is that unsubmitted package. Blake submits only after an explicit go via Atlas (hold: 1:22 PM PT Dec 13, 2026). After that submit → teardown → ledger closes at 0. |

---

## Dependency sketch

```
C0 ignition (HUMAN)
 ├── C1 platform ──────────────┐
 ├── C2 DDOT ingest ───────────┼── C4 Flink ── C5 Agent/Tables ──┐
 ├── C3 portal dims ───────────┘         │                      ├── C7 Opportunity Scan (stretch)
 └── C6 UI scaffold (mocks) ────────────┴── C6 wire live ──────┴── C8 submit
```

Critical path: **C0 → C1 → C2 → C4 → C5 → C8**. C3 and C6 scaffold are off the critical path but feed quality. C7 is above-the-line should-have.

---

## Checkpoints (PST)

### Sat Dec 12 — morning build window (before 11:30 AM PT family event)

**Target:** C0 done; C1 applied (or plan logged + apply in flight); C2 decode working and publishing if cluster up; C3 and C6 scaffold started in parallel; lane B contracts replacing placeholders.

**Done means:** topics exist; at least one DDOT vehicle path proven end-to-end or blocked only on apply; VERIFY green on landed PRs; BUDGET actuals ≤ planned cumulative for Sat trajectory (see path-to-zero: Sat EOD remaining ~$100).

**Hand-off before family event:** open PRs labeled; CYCLELOG line; no unpaid apply mid-flight without logged plan.

### Sat Dec 12 — evening

**Target:** C4 Flink enrichment green; C5 Agent or Lightning Table proof started; UI map on live or near-live data; C7 only if C4/C5 solid.

**Cut if behind:** skip QLINE/Open311; UI stays mock on opportunity panel; alerts optional.

### Sun Dec 13 — submit day

**Morning:** lock Transit Live demo path; finish C5 proof; capture Lineage screenshot, Flink query, schema, connector list.

**Afternoon:** C7 only if must-haves green; else freeze scope.

**Before 11:59 PM PST:** C8 checklist complete and verified, and the package is still unsubmitted. No agent submits the form. Blake submits only after an explicit go via Atlas. Teardown toward budget **0** waits until after that submit.

---

## Submission checklist (C8)

- [ ] Public GitHub repo link
- [ ] Stream Lineage screenshot (public link)
- [ ] Connector list (what feeds Kafka)
- [ ] Flink query (paste)
- [ ] Schema (paste)
- [ ] Streaming Agent and/or Lightning Tables in the product path
- [ ] Blake’s business-problem paragraph (human-written)
- [ ] BUDGET.md ledger current; teardown to 0 only after Blake submits (no agent runs teardown or the form submit before that)

## References

- [STEERING.md](STEERING.md) · [CYCLES.md](CYCLES.md) · [BACKLOG.md](BACKLOG.md) · [BUDGET.md](BUDGET.md) · [VERIFY.md](VERIFY.md) · [DATA_SOURCES.md](DATA_SOURCES.md)
