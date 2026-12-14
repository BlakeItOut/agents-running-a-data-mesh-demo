# CYCLELOG

One line per completed cycle after merge.

## Entry format

Base columns (unchanged for historical rows):

`date | unit | PR | gate result`

**Additive** token-accounting columns (append when known; do not rewrite history):

`tokens_in | tokens_out | model | est_cost_usd`

Full header for new rows:

| date | unit | PR | gate result | tokens_in | tokens_out | model | est_cost_usd |
| --- | --- | --- | --- | ---: | ---: | --- | ---: |

- `tokens_in` / `tokens_out` — agent-run token counts for the cycle’s primary builder (sum if multiple runs).
- `model` — model id used for that run (or primary run).
- `est_cost_usd` — estimated USD for those tokens (not Confluent envelope spend).
- Leave token cells blank when unknown; never invent numbers.

**Reverts:** every revert (human or `automated-revert`) appends a CYCLELOG row in the **same cycle** as the matching [REVERTS.md](REVERTS.md) ledger row. Use `unit` like `REVERT #<original-pr> (automated|human)` and put the failing gate run URL in `gate result`.

PR bodies should mirror the same four fields under a **Token accounting** heading (see [CYCLES.md](CYCLES.md) and [OBSERVABILITY.md](OBSERVABILITY.md)).

## Consolidated summaries

Gardeners may compress bookkeeping **above** this line. Historical rows below are never deleted or rewritten ([GARDENING.md](GARDENING.md)).

| Window | Roll-up | Pointers |
| --- | --- | --- |
| 2026-12-12 ignition + first builders | Rows whose bookkeeping PRs never landed. Steering core (#35): ODPS/ODCS SKIP; Terraform PASS; DDOT PASS. DDOT GTFS-RT poller (#42): ODPS/ODCS SKIP; Terraform PASS; DDOT feeds PASS; pytest 18 passed. Open311 poller (#44): ODPS/ODCS SKIP; Terraform PASS; DDOT PASS. Terraform standup/teardown pipeline (#48): PASS (ODPS/ODCS, Terraform, DDOT). Portal dim loaders — schools, DDOT stops, parcels spine (#50): PASS (ODPS/ODCS SKIP, Terraform PASS, DDOT PASS; CI verify-gate success); merged immediately via mistaken merge API while enabling auto-merge — builder no-self-merge violated, escalated on PR | #35 · #42 · #44 · #48 · #50 — source rows from #41 / #43 / #49 / #51 + #44 body ([GARDENING_SWEEP_2.md](GARDENING_SWEEP_2.md)) |
| 2026-12-12 ingest | DDOT + Open311 pollers wired; one live produce proof (vehicles retained=38); Open311 remains file-sink (no civic Kafka topic in Terraform) | #52 |
| 2026-12-12 Flink C4 | Enrichment SQL/TF landed; Actions deploy path fixed through dialect/API iterations; **enrich RUNNING** with dims published (routes=37, stops=5120); Stream Lineage captured | #53 → #55 → #56–#66 → run [48986857055](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48986857055) / #67 |

Superseded open bookkeeping PRs (close, do not merge): #41, #43, #49, #51 — see [GARDENING_SWEEP_1.md](GARDENING_SWEEP_1.md). Re-verified against `main` `3210cc2` and commented on each PR in [GARDENING_SWEEP_2.md](GARDENING_SWEEP_2.md); their rows now live in the roll-up above.

## Log

| date | unit | PR | gate result | tokens_in | tokens_out | model | est_cost_usd |
| --- | --- | --- | --- | ---: | ---: | --- | ---: |
| 2026-12-12 | Wire DDOT + Open311 pollers to live cluster (ingest-pollers GHA) | #52 | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; live produce vehicles=38; verify retained_messages=38; Open311 file_sink=2000 (civic topic not in Terraform) |  |  |  |  |
| 2026-12-12 | C4 Flink enrichment (vehicles ⋉ GTFS routes/stops) | [#53](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/53) | PASS (ODPS/ODCS, Terraform, DDOT feeds); live Flink statement apply blocked in agent workspace (no Confluent creds) — runbook: Actions terraform apply + publish_gtfs_dims | | | composer-2-fast | |
| 2026-12-12 | Deploy Flink statements via Actions (PR #52 cred pattern + Flink API RUNNING gate) | [#55](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/55) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; post-merge: FLINK_* env collision (#56) then DDL FAILED on value.format=json — follow-up uses json-registry + API deploy | | | | |
| 2026-12-12 | Flink enrich: drop unsupported PROCTIME; regular JOIN to upsert dims | [#62](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/62) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; prior #61: VIEW COMPLETED, enrich FAILED (`PROCTIME` unsupported) | | | | |
| 2026-12-12 | Flink raw VIEW: IF NOT EXISTS (no CREATE OR REPLACE) + keep COMPLETED | [#63](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/63) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; #62 deploy failed recreating existing VIEW | | | | |
| 2026-12-12 | Flink dim typed VIEWs (inferred key/val); enrich joins views not tables | [#64](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/64) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; #63: VIEW OK, enrich FAILED `route_id` not in dim `r` | | | | |
| 2026-12-12 | Flink enrich: keep materialized `key` as BYTES (no BYTES→STRING OR ALTER) | [#65](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/65) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; #64: views OK, enrich FAILED key type change | | | | |
| 2026-12-12 | Flink enrich: deterministic event_ts/enriched_ts (no CURRENT_TIMESTAMP) | [#66](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/66) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; #65: upsert determinism reject on CURRENT_TIMESTAMP | | | | |
| 2026-12-12 | Flink statements LIVE — enrich RUNNING (API deploy + dim publish) | [#55](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/55)→[#66](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/66); run [48986857055](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48986857055) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; enrich=RUNNING; dims published routes=37 stops=5120; Stream Lineage https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage | | | | |
| 2026-12-12 | Ops event backbone (all families + billing 3-layer + runrate; extends #46) | [#76](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/76) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; unit tests PASS | | | | |
| 2026-12-13 | Consolidation merge train — land #71+#72+#73+#74+#76 | consolidation | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; Credential inventory SKIP (no live inputs); ops-events unit tests PASS | | | | |
| 2026-12-13 | Streaming Agent Detroit Transit Live (enriched windows + service alerts → insights) | [#87](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/87) | agent statements RUNNING; insights consume agent_status=SUCCESS including 2 alert summaries; poller produce vehicles=96 alerts=2 | | | grok-4.7 | |
| 2026-12-13 | D Lightning Table on enriched vehicle positions | [#80](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/80) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; Credential inventory SKIP (no live inputs); RTCE phase ACTIVE topic=detroit.transit.enriched.vehicle_positions env=env-n9y8kv cluster=lkc-81owqp7; create [49120509810](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49120509810); read-back [49121098330](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49121098330) | | | grok-4.7 | |
| 2026-12-13 | Rebase #40 onto main: maturity model, GATE.md, maturity evidence on the ODPS/ODCS check | #40 | ODPS/ODCS PASS (M2 evidence PASS for build-events and mesh.telemetry); Terraform PASS; DDOT feeds PASS; Credential inventory SKIP (no live inputs) | | | grok-4.7 | |
| 2026-12-13 | Detroit Transit Live ODPS v1.1.0 + ODCS (maturity M2) | [#90](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/90) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; Credential inventory SKIP | | | grok-4.7 | |
| 2026-12-13 | Independent verifier — Streaming Agent (#87), Lightning Table (#80), dispatcher (#78) vs live Confluent read-back | [#89](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/89) | ODPS/ODCS PASS; Terraform PASS; DDOT feeds PASS; Credential inventory SKIP (no live inputs); verdicts: agent + Lightning PROVEN live; continuous flow PARTIAL; stop enrichment + retained bunching CONTRADICTED; dispatcher relaunched shipped BACKLOG item 1 (D2 FAILS); schedule unobserved — see VERIFICATION.md | unknown | unknown | claude-opus-5.5 (verifier, operating) | unknown |
| 2026-12-13 | Transit Live stop resolution, lineage diagnosis, enriched SLA | [#99](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/99) | ODPS/ODCS PASS; Terraform SKIP locally (no CLI; no .tf change vs main); DDOT feeds PASS; enriched replay stop_id 12/12; lineage HTTP 404 on wrong host and 401 on Schema Registry for Kafka/Flink keys; maturity stays M2 | | | grok-4.7 | |
