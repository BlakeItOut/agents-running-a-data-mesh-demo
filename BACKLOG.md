# BACKLOG — ordered work

Take the top unblocked item. Items marked **HUMAN** need a person; agents skip them until done.

Every item has a **mode** (`bug-fix` | `feature` | `investigation` | `shipping` | `swarm` | `arena`). Agents follow [STEERING.md](STEERING.md) poteto-mode routing. **`swarm` and `arena` are forbidden** until that item's verification skill exists and the gate is green.

Legend: `⚠️ no verification path` — item lacks a named `verify-*` skill (or product ODPS) that can prove its claims against the live artifact; do not escalate it to swarm/arena.

Deadline: **Sun Dec 13, 2026 11:59 PM PST**. Submission field map: [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md).

## Submission blockers (deadline risk order)

Missing / stale form fields first — highest risk of an invalid entry if left until late Sunday.

1. **Streaming Agent and/or Lightning Tables on the enriched stream (competition must-have).** Neither is shipped. Entry today uses Flink Materialized Table only (`flink/sql/03_enrich_vehicle_positions.sql`, statement RUNNING). Prefer one: enable Lightning Tables on `detroit.transit.enriched.vehicle_positions`, **or** land a minimal `CREATE AGENT` bound to the enriched stream. Do not claim either until CLI/Console/MCP read-back proves it. → [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) §3 — mode: `feature` — ⚠️ no verification path (extend `verify-confluent` with a Streaming Agent / Lightning Tables feature recipe before claiming done; Flink statement list alone is not product proof)
2. **HUMAN: Capture Stream Lineage screenshot and host a public image URL.** Console targets exist (`env-n9y8kv` / `lkc-81owqp7` stream-lineage) but are auth-walled; no `.png` / public link in repo. Form needs the hosted screenshot, not the Console URL. → checklist §2 — mode: `shipping` — ⚠️ no verification path (HUMAN artifact; no `verify-*` for hosted screenshot URL)
3. **One-screen UI + public app screenshot.** UI scaffold still missing (map, current-state board, opportunity feed, prompt bar). Form app-screenshot field has no source. Wire to live enriched stream if possible; mocks OK if labeled. → checklist §7 — mode: `feature` — ⚠️ no verification path (no `verify-*` UI skill; mock UI must not claim live stream proof)
4. **HUMAN: Blake’s business-problem paragraph** (own words on the form). AI draft is disqualifying. Listed here with no draft text. → checklist §8 — mode: `shipping`
5. **ODPS manifests + ODCS contracts for Detroit Transit Live with the real DDOT endpoints (no placeholders).** Still open; strengthens product claim even if not a named form paste field. — mode: `feature` — ⚠️ no verification path (`verify-detroit-transit-live` skill does not exist yet; create it with the ODPS in the same unit or immediately after; until then use `tools/verify/check_odps_odcs.sh` only as a schema gate)
6. **Stale paste/doc cleanup (lower risk once pastes are locked):** retire or clearly supersede `flink/sql/02b_create_enriched_vehicle_positions.sql` (`key` STRING) vs live Materialized Table (`key` BYTES); stop README/CLAUDE/TERRAFORM_GUIDE claiming 37 datagen connectors for this environment. → checklist §4 / §6 — mode: `feature`

## Done

7. ~~**HUMAN:** Merge PRs #32, #33, #34.~~ done — mode: `shipping`
8. ~~DDOT GTFS-RT poller decoding protobuf vehicle / trip / alert feeds to a raw ingest shape.~~ done (#42) — mode: `feature` (gate: `tools/verify/check_ddot_feeds.sh`)
9. ~~Dimension loaders for City of Detroit open data portal ArcGIS layers — Detroit Educational Institutions (schools) and DDOT bus stops.~~ done (#50) — mode: `feature`
10. ~~SeeClickFix Open311 poller for Detroit (agency 507, keyless).~~ done (#44) — mode: `feature`
11. ~~Generate Terraform plan from PR #33, log as evidence, then apply within [BUDGET.md](BUDGET.md) / scaffold defaults (no separate human approval).~~ live (`env-n9y8kv`) — mode: `shipping` (verification: [`verify-confluent`](.cursor/skills/verify-confluent/SKILL.md))
12. ~~**Flink enrichment (C4):** raw vehicle positions ⋉ static GTFS routes/stops → `detroit.transit.enriched.vehicle_positions` (SQL + Terraform statements); apply + publish dims if not yet live.~~ SQL+TF in #53; live RUNNING via `flink-statements` (run 48986857055 / #66–#67). Form Flink query + schema pastes **ready** from `flink/sql/03_enrich_vehicle_positions.sql`. — mode: `feature` (verification: [`verify-confluent`](.cursor/skills/verify-confluent/SKILL.md) → `features/flink.md`)
13. ~~Public GitHub repo link.~~ ready — https://github.com/BlakeItOut/agents-running-a-data-mesh-demo — mode: `shipping`
14. ~~Connector list for the form.~~ ready to paste — no Confluent Connect; DDOT GTFS-RT poller + GTFS dim publisher (see checklist §4). — mode: `feature`

## Gate hardenings (from [GATE_AUDIT.md](GATE_AUDIT.md))

Larger than a one-file change; do not weaken existing checks when implementing.

10. **Hygiene job:** `tools/verify/check_hygiene.sh` scanning the **full** PR merge-base diff (not a sample) plus known sensitive paths (`.env`, `*.tfstate`, key material); wire into `run_all.sh` and `verify-gate.yml`. — mode: `feature`
11. **`MATURITY.md` + maturity-evidence check:** define levels and required evidence; fail ODPS/ODCS (or a dedicated check) when `customProperties.maturity` is set without that evidence. Today `mesh.telemetry` claims `M2` with no gate. — mode: `feature` — ⚠️ no verification path until maturity-evidence check exists (pairs with [`verify-mesh-telemetry`](.cursor/skills/verify-mesh-telemetry/SKILL.md) once gated)
12. **Contracts fail-closed:** when `data-products/` (or product claims) exist, do not allow ODPS/ODCS `SKIP` via deleting all `*.odps.yaml` / `*.odcs.yaml`; treat empty discovery as FAIL if products are expected. — mode: `feature`
13. **Vendor Bitol JSON Schemas** into `tools/verify/schemas/` (still commit-pinned) so the gate does not depend on live GitHub raw fetches. — mode: `feature`
14. **Feeds protobuf decode:** parse GTFS-RT `FeedMessage` with the ingest stack; reject non-empty bogus bodies that only set a protobuf Content-Type. — mode: `feature`
15. **Terraform plan / declared↔actual in CI:** extend beyond `validate` — plan evidence and/or Confluent CLI read-back job aligned with [VERIFICATION.md](VERIFICATION.md). — mode: `feature` (verification target: [`verify-confluent`](.cursor/skills/verify-confluent/SKILL.md))
16. **`GATE.md`:** short canonical map of jobs ↔ scripts ↔ STEERING claims (audit currently substitutes [GATE_AUDIT.md](GATE_AUDIT.md) because `GATE.md` was missing). — mode: `feature`

### Data products (verification inventory)

| Product | Status | Mode for follow-on work | Verification skill |
| --- | --- | --- | --- |
| `mesh.telemetry` | ODPS + ODCS in tree | `feature` / `bug-fix` | [`verify-mesh-telemetry`](.cursor/skills/verify-mesh-telemetry/SKILL.md) |
| Detroit Transit Live | Not yet ODPS (item 5) | `feature` | ⚠️ none |
| Detroit Opportunity Scan | Not started | `feature` | ⚠️ none |

See [CYCLES.md](CYCLES.md).
