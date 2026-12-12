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
15. ~~Credential/exposure audit + repeatable inventory check.~~ done (`SECURITY_AUDIT.md`, `tools/verify/check_credential_inventory.*`, `credential-inventory` workflow) — #72.

## Gate hardenings (from [GATE_AUDIT.md](GATE_AUDIT.md))

Larger than a one-file change; do not weaken existing checks when implementing.

16. **Hygiene job:** `tools/verify/check_hygiene.sh` scanning the **full** PR merge-base diff (not a sample) plus known sensitive paths (`.env`, `*.tfstate`, key material); wire into `run_all.sh` and `verify-gate.yml`.
17. **`MATURITY.md` + maturity-evidence check:** define levels and required evidence; fail ODPS/ODCS (or a dedicated check) when `customProperties.maturity` is set without that evidence. Today `mesh.telemetry` claims `M2` with no gate.
18. **Contracts fail-closed:** when `data-products/` (or product claims) exist, do not allow ODPS/ODCS `SKIP` via deleting all `*.odps.yaml` / `*.odcs.yaml`; treat empty discovery as FAIL if products are expected.
19. **Vendor Bitol JSON Schemas** into `tools/verify/schemas/` (still commit-pinned) so the gate does not depend on live GitHub raw fetches.
20. **Feeds protobuf decode:** parse GTFS-RT `FeedMessage` with the ingest stack; reject non-empty bogus bodies that only set a protobuf Content-Type.
21. **Terraform plan / declared↔actual in CI:** extend beyond `validate` — plan evidence and/or Confluent CLI read-back job aligned with [VERIFICATION.md](VERIFICATION.md).
22. **`GATE.md`:** short canonical map of jobs ↔ scripts ↔ STEERING claims (audit currently substitutes [GATE_AUDIT.md](GATE_AUDIT.md) because `GATE.md` was missing).

## Security remediations (from [SECURITY_AUDIT.md](SECURITY_AUDIT.md))

Appended from the credential-exposure audit (#72). Not performed in that PR — agents must not rotate/revoke credentials without HUMAN direction.

23. **HUMAN (security E1/E3):** In Confluent Cloud, **revoke** orphan Kafka API key id `E2KJSQQ3OUCJJVYN` (printed with its `spec.secret` in terraform apply run `48923668433`). Do not allowlist it. Confirm no other unmanaged `detroit-transit-*` keys remain via `credential-inventory` workflow.
24. **HUMAN (security E1):** Treat the leaked secret from run `48923668433` as compromised even after revoke — ensure that key cannot authenticate; if the same material was reused anywhere, rotate those dependents too.
25. **HUMAN (security E2):** Decide how to stop shipping plaintext secrets in the `terraform-state` Actions artifact (encrypt artifact, remote backend, or split non-secret state). Until then, assume every collaborator with `actions:read` can read cluster/Flink API secrets; **rotate** `2QBKV3VUSK5LVVLT` / `LRWVISD5ALNGF5I2` after any suspected unauthorized download and update `credential_inventory.expected.json`.
26. **HUMAN (security E2):** Delete or expire historical `terraform-state` / `terraform-plan-*` artifacts that predate rotation (especially failed apply runs `#2`–`#5`).
27. **Workflow hardening (security E1):** Redact / avoid teeing raw Terraform provider errors that embed Confluent `ApiKey` JSON (`spec.secret`) into Actions logs — e.g. scrub `raw error body` or fail without dumping provider stderr verbatim.
28. **HUMAN:** Add optional repo secret `INVENTORY_GITHUB_TOKEN` (fine-grained: Actions secrets metadata read / admin) so `credential-inventory` can fail on **unregistered GitHub secret names**; then run the workflow once, register intended Cloud API key id(s) into `cloud_control_plane_ids`, and set `fail_on_unknown_cloud_key` to `true` if desired.

See [CYCLES.md](CYCLES.md), [SECURITY_AUDIT.md](SECURITY_AUDIT.md), and [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md).
