# BACKLOG — ordered work

Take the top **unblocked** item. Items marked **HUMAN** need a person; agents skip them until done.

**Lanes:** **A** platform · **B** contracts + UI · **C** ingest · **D** agent / Lightning Tables · **G** garden · **H** human  
**Verify:** every open item names how done is proven.  
**Ordering:** deadline-risk first (submission **Sun Dec 13, 2026 11:59 PM PST**).  
Gardeners groom this list; they do not merge feature code ([GARDENING.md](GARDENING.md)).

Every item has a **mode** (`bug-fix` | `feature` | `investigation` | `shipping` | `swarm` | `arena`). Agents follow [STEERING.md](STEERING.md) poteto-mode routing. **`swarm` and `arena` are forbidden** until that item's verification skill exists and the gate is green.

Legend: `⚠️ no verification path` — item lacks a named `verify-*` skill (or product ODPS) that can prove its claims against the live artifact; do not escalate it to swarm/arena.

Deadline: **Sun Dec 13, 2026 11:59 PM PST**. Submission field map: [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md).

## Submission blockers (deadline risk order)

Missing / stale form fields first — highest risk of an invalid entry if left until late Sunday. (From #69; append-merged with gardening lanes + #73 poteto-mode labels.)

1. **H — HUMAN: Capture Stream Lineage screenshot and host a public image URL.** Console targets exist (`env-n9y8kv` / `lkc-81owqp7` stream-lineage) but are auth-walled; no `.png` / public link in repo. Form needs the hosted screenshot, not the Console URL. → checklist §2 — mode: `shipping` — ⚠️ no verification path (HUMAN artifact; no `verify-*` for hosted screenshot URL)  
   Retained earlier entry from the submission-package branch, superseded: Streaming Agent and/or Lightning Tables were still listed as unproven (`No CREATE AGENT on main`; PR #80 had not read back phase ACTIVE). Those claims predate #87 and #80. Both are in Done.
   **Verify:** public image URL in checklist / submission package.

3. **H — HUMAN: Blake’s business-problem paragraph** (own words on the form). AI draft is disqualifying. Listed here with no draft text. → checklist §8 — mode: `shipping`  
   **Verify:** Blake confirms text is human-authored and pasted.

4. ~~**B — ODPS manifests + ODCS contracts for Detroit Transit Live with the real DDOT endpoints (no placeholders).**~~ done (`data-products/detroit-transit-live/`, maturity **M2**). PR #34 stayed open, so the manifests use the pinned official Bitol schemas. A dedicated `verify-detroit-transit-live` skill is still absent. Do not swarm this product. — mode: `feature`  
   **Verify:** `tools/verify/check_odps_odcs.sh` PASS. Endpoints are the live DDOT feeds, cluster `lkc-81owqp7`, pool `lfcp-mvx85ox`, and the ArcGIS layers in [DATA_SOURCES.md](DATA_SOURCES.md).  
   Retained earlier entry (same bullet, superseded by the done line): Still open; strengthens product claim even if not a named form paste field. Open [#34](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/34) may seed templates — rebase or re-cut onto `main`. — mode: `feature` — ⚠️ no verification path (`verify-detroit-transit-live` skill does not exist yet; create it with the ODPS in the same unit or immediately after; until then use `tools/verify/check_odps_odcs.sh` only as a schema gate). Earlier verify line: `tools/verify` ODPS/ODCS PASS; manifest endpoints match [DATA_SOURCES.md](DATA_SOURCES.md); no `PLACEHOLDER` feed URLs.

5. **G — Stale paste/doc cleanup (lower risk once pastes are locked):** retire or clearly supersede `flink/sql/02b_create_enriched_vehicle_positions.sql` (`key` STRING) vs live Materialized Table (`key` BYTES); stop README/CLAUDE/TERRAFORM_GUIDE claiming 37 datagen connectors for this environment. → checklist §4 / §6 — mode: `feature`  
   **Verify:** cited claims match repo tree; superseded SQL clearly marked.

## Gardening / ops hygiene (from GARDENING_SWEEP_1 — keep alongside blockers)

6. **C — Feed producer freshness + `dataquality.*` backbone:** ensure producers leave successful evidence while the demo cluster is live, and that the events backbone emits `dataquality.*` for gardeners to consume (`ingest-pollers` had **0** Actions runs at gardening sweep 1; gardeners consume backbone events rather than owning standing HTTP polls). — mode: `feature`  
   **Verify:** recent `dataquality.feed.checked` / `dataquality.producer.success` on `detroit.transit.ops.events` (backbone in-tree via #76), **or** interim: `gh run list --workflow=ingest-pollers.yml` / `ops-events-dataquality.yml` success with retained_messages cited.

7. **A/C — Deploy the [Detroit Open311 product](data-products/open311/README.md):** apply the Terraform-declared `detroit.civic.open311.requests` topic and run the Kafka poller against `lkc-81owqp7`. — mode: `feature`
   **Verify:** scoped Terraform plan, topic CLI read-back, and nonzero count plus payload shape from a fresh Kafka produce/read-back on that cluster.
   Retained earlier entry (same bullet, superseded by the deploy line): either add `detroit.civic.raw.open311_requests` (or chosen name) via Terraform + wire Kafka sink, or explicitly scope submission to file-sink-only and say so in ODPS limitations. Earlier verify line: Terraform plan logged + topic in CLI/MCP read-back, **or** submission docs/ODPS limitations state file-sink-only with evidence path.

8. ~~**G/B — Land maturity model + gate docs** (rebase [#40](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/40) or re-cut `MATURITY.md` / `GATE.md`) before any product claims **M3+**.~~ done in #40. — mode: `feature`  
   **Verify:** `MATURITY.md` and `GATE.md` in tree; `tools/verify/check_odps_odcs.sh` runs `.github/scripts/check_contracts.py`.

9. **G — Doc-drift patch:** bring [PLAN.md](PLAN.md) current-state, [README.md](README.md) architecture/features, and/or replace superseding guidance for [docs/project/VISION_AND_STATUS.md](docs/project/VISION_AND_STATUS.md) into alignment with Detroit-transit `main` (see [GARDENING_SWEEP_1.md](GARDENING_SWEEP_1.md)). — mode: `feature`  
    **Verify:** cited claims match repo tree; no “37 datagen topics” as current architecture.

10. **H — Blake stale-surface close-out** (gardeners only flag): close superseded PRs **#31, #41, #43, #46, #49, #51** (#30 already closed); each carries a gardener "ready to close" comment naming what superseded it ([GARDENING_SWEEP_2.md](GARDENING_SWEEP_2.md)). Prune orphan branches / spent Actions artifacts listed in sweeps 1–2 when safe. — mode: `shipping`  
    **Verify:** `gh pr list --state open` no longer lists those six; flag list checked off in a later gardening sweep.  
    Retained earlier sweep-1 list: close superseded PRs **#30, #31, #41, #43, #49, #51**. Sweep 2 drops #30 because it is already closed and adds #46.

11. **B/H — Submission package (C8) remainder:** Stream Lineage public screenshot and BUDGET teardown plan. [SUBMISSION.md](SUBMISSION.md) has the 2026-12-13 form values, including Blake's approved business-problem paragraph. **Submit hold:** stage only. No agent submits the form. Finish line is a complete, verified, unsubmitted package. Blake submits only after an explicit go via Atlas (1:22 PM PT Dec 13, 2026). — mode: `shipping`  
    **Verify:** checklist complete in-repo; [VERIFY.md](VERIFY.md) applicable checks PASS; form still unsubmitted.

## Done

Append-merged from `main` (#68/#69) and gardening sweep 1 — history kept, not rewritten. Credential audit Done item from #72 appended here. Modes from #73 applied where known.

1. ~~**HUMAN:** Merge ignition PRs #32, #33, #35 (steering).~~ done — **#34 ODPS standards still open** (tracked above as Transit Live contracts) — mode: `shipping`
2. ~~DDOT GTFS-RT poller decoding protobuf vehicle / trip / alert feeds to a raw ingest shape.~~ done (#42) — mode: `feature` (gate: `tools/verify/check_ddot_feeds.sh`)
3. ~~Dimension loaders for City of Detroit open data portal ArcGIS layers — Detroit Educational Institutions (schools) and DDOT bus stops.~~ done (#50) — mode: `feature`
4. ~~SeeClickFix Open311 poller for Detroit (agency 507, keyless).~~ done (#44) — mode: `feature`
5. ~~Generate Terraform plan from PR #33, log as evidence, then apply within [BUDGET.md](BUDGET.md) / scaffold defaults (no separate human approval).~~ live (`env-n9y8kv`) — mode: `shipping` (verification: [`verify-confluent`](.cursor/skills/verify-confluent/SKILL.md))
6. ~~**Flink enrichment (C4):** raw vehicle positions ⋉ static GTFS routes/stops → `detroit.transit.enriched.vehicle_positions` (SQL + Terraform statements); apply + publish dims if not yet live.~~ SQL+TF in #53; live RUNNING via `flink-statements` (run 48986857055 / #66–#67). Form Flink query + schema pastes **ready** from `flink/sql/03_enrich_vehicle_positions.sql`. — mode: `feature` (verification: [`verify-confluent`](.cursor/skills/verify-confluent/SKILL.md) → `features/flink.md`)
7. ~~Public GitHub repo link.~~ ready — https://github.com/BlakeItOut/agents-running-a-data-mesh-demo — mode: `shipping`
8. ~~Connector list for the form.~~ ready to paste — no Confluent Connect; DDOT GTFS-RT poller + GTFS dim publisher (see checklist §4). — mode: `feature`
9. ~~Credential/exposure audit + repeatable inventory check.~~ done (`SECURITY_AUDIT.md`, `tools/verify/check_credential_inventory.*`, `credential-inventory` workflow) — #72 — mode: `investigation`
10. ~~Ops event backbone (all families + billing 3-layer + runrate; extends #46).~~ done (`data-products/build-events/`, `tools/ops_events/`, `events/DESIGN.md`, ops-events workflows) — #76 — mode: `feature`
11. ~~Streaming Agent on the enriched stream and service alerts.~~ done (`flink/agents/`, statements RUNNING, insights consumed) — #87 — mode: `feature` (verification: [`verify-confluent`](.cursor/skills/verify-confluent/SKILL.md) → `features/streaming-agent.md`)

12. ~~**D — Lightning Table on the enriched stream.**~~ done — `confluent_rtce_topic.enriched_vehicle_positions` phase **ACTIVE** (env `env-n9y8kv`, cluster `lkc-81owqp7`, AWS us-east-1). Create run [49120509810](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49120509810); read-back [49121098330](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49121098330) (`GET /rtce/v1/rtce-topics`, 2026-12-13T14:23:45Z). Proof: [docs/evidence/lightning-enriched.proof.json](docs/evidence/lightning-enriched.proof.json). — mode: `feature` (verification: [`verify-confluent`](.cursor/skills/verify-confluent/SKILL.md) → `features/lightning-tables.md`)

13. ~~Maturity model, `GATE.md`, and maturity-evidence check on the ODPS/ODCS gate.~~ done (`MATURITY.md`, `GATE.md`, `.github/scripts/check_contracts.py`) — #40 — mode: `feature`

14. ~~**B — One-screen UI + public app screenshot.**~~ done — prompt bar, map, current-state board, and opportunity feed on [ui/index.html](ui/index.html), restyled dark. Desktop and mobile screenshots: [docs/evidence/ui/app-screenshot-desktop.png](docs/evidence/ui/app-screenshot-desktop.png), [docs/evidence/ui/app-screenshot-mobile.png](docs/evidence/ui/app-screenshot-mobile.png). Vehicle pins are the public GTFS-RT feed joined in this process. The amber line states the page does not read Kafka topic `detroit.transit.enriched.vehicle_positions`. Schools, stops, and parcels are committed snapshots. [#45](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/45) stays open: it conflicts with `main` and would replace this scan with mock JSON. — mode: `feature` — ⚠️ no `verify-*` UI skill; the screenshot is not proof of the Kafka enriched topic.

## Gate hardenings (from [GATE_AUDIT.md](GATE_AUDIT.md) / #68)

Larger than a one-file change; do not weaken existing checks when implementing.

13. **Hygiene job:** `tools/verify/check_hygiene.sh` scanning the **full** PR merge-base diff (not a sample) plus known sensitive paths (`.env`, `*.tfstate`, key material); wire into `run_all.sh` and `verify-gate.yml`. — mode: `feature`
14. ~~**`MATURITY.md` + maturity-evidence check:** define levels and required evidence; fail ODPS/ODCS (or a dedicated check) when `customProperties.maturity` is set without that evidence.~~ done in #40 (`.github/scripts/check_contracts.py`, wired from `tools/verify/check_odps_odcs.sh`). — mode: `feature`
15. **Contracts fail-closed:** when `data-products/` (or product claims) exist, do not allow ODPS/ODCS `SKIP` via deleting all `*.odps.yaml` / `*.odcs.yaml`; treat empty discovery as FAIL if products are expected. — mode: `feature`
16. **Vendor Bitol JSON Schemas** into `tools/verify/schemas/` (still commit-pinned) so the gate does not depend on live GitHub raw fetches. — mode: `feature`
17. **Feeds protobuf decode:** parse GTFS-RT `FeedMessage` with the ingest stack; reject non-empty bogus bodies that only set a protobuf Content-Type. — mode: `feature`
18. **Terraform plan / declared↔actual in CI:** extend beyond `validate` — plan evidence and/or Confluent CLI read-back job aligned with [VERIFICATION.md](VERIFICATION.md). — mode: `feature` (verification target: [`verify-confluent`](.cursor/skills/verify-confluent/SKILL.md); also advanced by #71 `reconcile-confluent`)
19. ~~**`GATE.md`:** short canonical map of jobs ↔ scripts ↔ STEERING claims (audit currently substitutes [GATE_AUDIT.md](GATE_AUDIT.md) because `GATE.md` was missing).~~ done in #40. — mode: `feature`

### Data products (verification inventory)

| Product | Status | Mode for follow-on work | Verification skill |
| --- | --- | --- | --- |
| `mesh.telemetry` | ODPS + ODCS in tree | `feature` / `bug-fix` | [`verify-mesh-telemetry`](.cursor/skills/verify-mesh-telemetry/SKILL.md) |
| Detroit Transit Live | ODPS + ODCS in `data-products/detroit-transit-live/` (M2) | `feature` | `tools/verify/check_odps_odcs.sh`. No `verify-detroit-transit-live` skill yet. |
| Detroit Opportunity Scan | Not started | `feature` | ⚠️ none |

## Reconciliation follow-ups (from #71)

Appended after sibling merges #68/#69/#75; do not drop earlier history above. Numbers continue after gate hardenings (renumbered in consolidation merge train to avoid colliding with items 13–19).

20. **Reconcile drift:** `detroit.transit.enriched.vehicle_positions` live `retention.ms=-1` vs Terraform `604800000` — decide whether to accept materialization defaults (update `var.topic_config` / ignore_changes) or restore 7-day retention via plan/apply. Evidence: [RECONCILIATION.md](RECONCILIATION.md). — mode: `bug-fix`
21. **Unplanned topics:** inventory / decide fate of Flink typed topics `detroit_transit_dim_gtfs_routes_typed`, `detroit_transit_dim_gtfs_stops_typed`, `detroit_transit_raw_vehicle_positions_typed` (not in Terraform) — import, document as Flink side effects, or delete after demo. — mode: `investigation`
22. **BUDGET amendment:** map live `CREATE OR ALTER MATERIALIZED TABLE` enrich path to plan line **B3** (Lightning / materialization) vs **B1** (Flink SQL CFU); note live pool `current_cfu=1` (PROVISIONED); update [BUDGET.md](BUDGET.md) footprint text for dim topics + Flink IAM beyond the original four-topic #33 sentence; log ledger actuals for cluster hours since apply. Defer to [BUDGET.md](BUDGET.md) / revert-budget rules from #75 where those define the same envelope controls. — mode: `feature`
23. **Docs drift:** PR #67 / CYCLELOG claimed enrich **RUNNING**; live Statements API shows **COMPLETED** (`sql_kind=CREATE_OR_ALTER_MATERIALIZED_TABLE`). Align CYCLELOG / runbook language with materialization semantics. — mode: `bug-fix`
24. ~~**Confirm zero-drift plan:** attach latest `reconcile-confluent` workflow `Plan:` summary to [RECONCILIATION.md](RECONCILIATION.md).~~ done in #71 — **not** zero drift (`0/1/0`; only enriched `retention.ms` update). Do **not** apply from the reconcile PR; remediate via backlog #20. — mode: `shipping`

## Security remediations (from [SECURITY_AUDIT.md](SECURITY_AUDIT.md))

Appended from the credential-exposure audit (#72). Not performed in that PR — agents must not rotate/revoke credentials without HUMAN direction. Numbers continue after reconciliation follow-ups (renumbered in consolidation merge train).

25. **HUMAN (security E1/E3):** In Confluent Cloud, **revoke** orphan Kafka API key id `E2KJSQQ3OUCJJVYN` (printed with its `spec.secret` in terraform apply run `48923668433`). Do not allowlist it. Confirm no other unmanaged `detroit-transit-*` keys remain via `credential-inventory` workflow. — mode: `shipping`
26. **HUMAN (security E1):** Treat the leaked secret from run `48923668433` as compromised even after revoke — ensure that key cannot authenticate; if the same material was reused anywhere, rotate those dependents too. — mode: `shipping`
27. **HUMAN (security E2):** Decide how to stop shipping plaintext secrets in the `terraform-state` Actions artifact (encrypt artifact, remote backend, or split non-secret state). Until then, assume every collaborator with `actions:read` can read cluster/Flink API secrets; **rotate** `2QBKV3VUSK5LVVLT` / `LRWVISD5ALNGF5I2` after any suspected unauthorized download and update `credential_inventory.expected.json`. — mode: `feature`
28. **HUMAN (security E2):** Delete or expire historical `terraform-state` / `terraform-plan-*` artifacts that predate rotation (especially failed apply runs `#2`–`#5`). — mode: `shipping`
29. **Workflow hardening (security E1):** Redact / avoid teeing raw Terraform provider errors that embed Confluent `ApiKey` JSON (`spec.secret`) into Actions logs — e.g. scrub `raw error body` or fail without dumping provider stderr verbatim. — mode: `bug-fix`
30. **HUMAN:** Add optional repo secret `INVENTORY_GITHUB_TOKEN` (fine-grained: Actions secrets metadata read / admin) so `credential-inventory` can fail on **unregistered GitHub secret names**; then run the workflow once, register intended Cloud API key id(s) into `cloud_control_plane_ids`, and set `fail_on_unknown_cloud_key` to `true` if desired. — mode: `feature`

## Data verification mismatches (from [DATA_VERIFICATION.md](DATA_VERIFICATION.md) / PR #74)

Appended after sibling BACKLOG restructure (#68/#69/#75); do not drop these audit findings. Numbers continue after security remediations (renumbered in consolidation merge train; original #74 items were 17–19).

31. ~~**Data verification mismatch:** ODCS/ODPS for Detroit Transit Live (raw + enriched vehicle positions) still missing.~~ done with item 4 (`data-products/detroit-transit-live/`). The contracts follow the poller JSON and the materialized-table columns, and they record the Avro-vs-JSON drift from the 2026-12-13 read-back. — mode: `feature`
32. **Data verification mismatch:** PR #52’s “38 records on `detroit.transit.raw.vehicle_positions`” is **not** proven by GitHub Actions — `ingest-pollers` has **0** workflow runs (dispatch was 403); only an agent-VM watermark log showed `retained_messages=38`. Run `ingest-pollers` from Actions, keep the run URL + count-only logs as durable evidence ([DATA_VERIFICATION.md](DATA_VERIFICATION.md) §4). — mode: `bug-fix`
33. **Data verification mismatch:** Separate **produce emit count** from **topic retained watermark**, and capture a pre-produce baseline — PR #52 equated “38 produced” with `retained_messages=38` without a producer log line or empty-topic baseline ([DATA_VERIFICATION.md](DATA_VERIFICATION.md) §4). — mode: `bug-fix`

## Gardening follow-ups (from [GARDENING_SWEEP_2.md](GARDENING_SWEEP_2.md))

34. **G — Legacy `scripts/setup-agents-env.sh` reads Terraform outputs that do not exist** (`kafka_api_key`, `kafka_api_secret`, `cluster_id`, `schema_registry_*`); `terraform/outputs.tf` exposes `cluster_admin_api_key`, `cluster_admin_api_secret`, `kafka_cluster_id`. Salvaged from stale #31 (whose `implementation.py` rename to `data_mesh_env` is wrong — live resource is `confluent_environment.detroit_transit`). Post-submit; not critical path. — mode: `bug-fix`  
    **Verify:** every `jq -r '.<name>.value'` in the script matches an `output "<name>"` in `terraform/outputs.tf`; missing outputs are dropped or added deliberately.

See [CYCLES.md](CYCLES.md) · [GARDENING.md](GARDENING.md) · [GARDENING_SWEEP_1.md](GARDENING_SWEEP_1.md) · [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) · [RECONCILIATION.md](RECONCILIATION.md) · [SECURITY_AUDIT.md](SECURITY_AUDIT.md) · [DATA_VERIFICATION.md](DATA_VERIFICATION.md) · [STEERING.md](STEERING.md).
