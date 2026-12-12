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

## Gate hardenings (from [GATE_AUDIT.md](GATE_AUDIT.md))

Larger than a one-file change; do not weaken existing checks when implementing.

10. **Hygiene job:** `tools/verify/check_hygiene.sh` scanning the **full** PR merge-base diff (not a sample) plus known sensitive paths (`.env`, `*.tfstate`, key material); wire into `run_all.sh` and `verify-gate.yml`.
11. **`MATURITY.md` + maturity-evidence check:** define levels and required evidence; fail ODPS/ODCS (or a dedicated check) when `customProperties.maturity` is set without that evidence. Today `mesh.telemetry` claims `M2` with no gate.
12. **Contracts fail-closed:** when `data-products/` (or product claims) exist, do not allow ODPS/ODCS `SKIP` via deleting all `*.odps.yaml` / `*.odcs.yaml`; treat empty discovery as FAIL if products are expected.
13. **Vendor Bitol JSON Schemas** into `tools/verify/schemas/` (still commit-pinned) so the gate does not depend on live GitHub raw fetches.
14. **Feeds protobuf decode:** parse GTFS-RT `FeedMessage` with the ingest stack; reject non-empty bogus bodies that only set a protobuf Content-Type.
15. **Terraform plan / declared↔actual in CI:** extend beyond `validate` — plan evidence and/or Confluent CLI read-back job aligned with [VERIFICATION.md](VERIFICATION.md).
16. **`GATE.md`:** short canonical map of jobs ↔ scripts ↔ STEERING claims (audit currently substitutes [GATE_AUDIT.md](GATE_AUDIT.md) because `GATE.md` was missing).

## Reconciliation follow-ups (from #71)

Appended after sibling merges #68/#69/#75; do not drop earlier history above.

17. **Reconcile drift:** `detroit.transit.enriched.vehicle_positions` live `retention.ms=-1` vs Terraform `604800000` — decide whether to accept materialization defaults (update `var.topic_config` / ignore_changes) or restore 7-day retention via plan/apply. Evidence: [RECONCILIATION.md](RECONCILIATION.md).
18. **Unplanned topics:** inventory / decide fate of Flink typed topics `detroit_transit_dim_gtfs_routes_typed`, `detroit_transit_dim_gtfs_stops_typed`, `detroit_transit_raw_vehicle_positions_typed` (not in Terraform) — import, document as Flink side effects, or delete after demo.
19. **BUDGET amendment:** map live `CREATE OR ALTER MATERIALIZED TABLE` enrich path to plan line **B3** (Lightning / materialization) vs **B1** (Flink SQL CFU); note live pool `current_cfu=1` (PROVISIONED); update [BUDGET.md](BUDGET.md) footprint text for dim topics + Flink IAM beyond the original four-topic #33 sentence; log ledger actuals for cluster hours since apply. Defer to [BUDGET.md](BUDGET.md) / revert-budget rules from #75 where those define the same envelope controls.
20. **Docs drift:** PR #67 / CYCLELOG claimed enrich **RUNNING**; live Statements API shows **COMPLETED** (`sql_kind=CREATE_OR_ALTER_MATERIALIZED_TABLE`). Align CYCLELOG / runbook language with materialization semantics.
21. ~~**Confirm zero-drift plan:** attach latest `reconcile-confluent` workflow `Plan:` summary to [RECONCILIATION.md](RECONCILIATION.md).~~ done in #71 — **not** zero drift (`0/1/0`; only enriched `retention.ms` update). Do **not** apply from the reconcile PR; remediate via backlog #17.

See [CYCLES.md](CYCLES.md).
