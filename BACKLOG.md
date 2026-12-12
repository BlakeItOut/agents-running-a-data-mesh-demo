# BACKLOG — ordered work

Take the top unblocked item. Items marked **HUMAN** need a person; agents skip them until done.

Deadline: **Sun Dec 13, 2026 11:59 PM PST**. Submission field map: [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md).

## Submission blockers (deadline risk order)

Missing / stale form fields first — highest risk of an invalid entry if left until late Sunday.

1. **Streaming Agent and/or Lightning Tables on the enriched stream (competition must-have).** Neither is shipped. Entry today uses Flink Materialized Table only (`flink/sql/03_enrich_vehicle_positions.sql`, statement RUNNING). Prefer one: enable Lightning Tables on `detroit.transit.enriched.vehicle_positions`, **or** land a minimal `CREATE AGENT` bound to the enriched stream. Do not claim either until CLI/Console/MCP read-back proves it. → [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) §3
2. **HUMAN: Capture Stream Lineage screenshot and host a public image URL.** Console targets exist (`env-n9y8kv` / `lkc-81owqp7` stream-lineage) but are auth-walled; no `.png` / public link in repo. Form needs the hosted screenshot, not the Console URL. → checklist §2
3. **One-screen UI + public app screenshot.** UI scaffold still missing (map, current-state board, opportunity feed, prompt bar). Form app-screenshot field has no source. Wire to live enriched stream if possible; mocks OK if labeled. → checklist §7
4. **HUMAN: Blake’s business-problem paragraph** (own words on the form). AI draft is disqualifying. Listed here with no draft text. → checklist §8
5. **ODPS manifests + ODCS contracts for Detroit Transit Live with the real DDOT endpoints (no placeholders).** Still open; strengthens product claim even if not a named form paste field.
6. **Stale paste/doc cleanup (lower risk once pastes are locked):** retire or clearly supersede `flink/sql/02b_create_enriched_vehicle_positions.sql` (`key` STRING) vs live Materialized Table (`key` BYTES); stop README/CLAUDE/TERRAFORM_GUIDE claiming 37 datagen connectors for this environment. → checklist §4 / §6

## Done

7. ~~**HUMAN:** Merge PRs #32, #33, #34.~~ done
8. ~~DDOT GTFS-RT poller decoding protobuf vehicle / trip / alert feeds to a raw ingest shape.~~ done (#42)
9. ~~Dimension loaders for City of Detroit open data portal ArcGIS layers — Detroit Educational Institutions (schools) and DDOT bus stops.~~ done (#50)
10. ~~SeeClickFix Open311 poller for Detroit (agency 507, keyless).~~ done (#44)
11. ~~Generate Terraform plan from PR #33, log as evidence, then apply within [BUDGET.md](BUDGET.md) / scaffold defaults (no separate human approval).~~ live (`env-n9y8kv`)
12. ~~**Flink enrichment (C4):** raw vehicle positions ⋉ static GTFS routes/stops → `detroit.transit.enriched.vehicle_positions` (SQL + Terraform statements); apply + publish dims if not yet live.~~ SQL+TF in #53; live RUNNING via `flink-statements` (run 48986857055 / #66–#67). Form Flink query + schema pastes **ready** from `flink/sql/03_enrich_vehicle_positions.sql`.
13. ~~Public GitHub repo link.~~ ready — https://github.com/BlakeItOut/agents-running-a-data-mesh-demo
14. ~~Connector list for the form.~~ ready to paste — no Confluent Connect; DDOT GTFS-RT poller + GTFS dim publisher (see checklist §4).

See [CYCLES.md](CYCLES.md).
