# BACKLOG — ordered work

Take the top unblocked item. Items marked **HUMAN** need a person; agents skip them until done.

1. ~~**HUMAN:** Merge PRs #32, #33, #34.~~ done
2. ~~DDOT GTFS-RT poller decoding protobuf vehicle / trip / alert feeds to a raw ingest shape.~~ done (#42)
3. ~~Dimension loaders for City of Detroit open data portal ArcGIS layers — Detroit Educational Institutions (schools) and DDOT bus stops.~~ done (#50)
4. ~~SeeClickFix Open311 poller for Detroit (agency 507, keyless).~~ done (#44)
5. ODPS manifests + ODCS contracts for Detroit Transit Live with the real DDOT endpoints (no placeholders).
6. One-screen UI scaffold: live map, current-state board, ranked opportunity feed, prompt bar — mock data until streams land.
7. ~~Generate Terraform plan from PR #33, log as evidence, then apply within [BUDGET.md](BUDGET.md) / scaffold defaults (no separate human approval).~~ live (`env-n9y8kv`)
8. ~~**Flink enrichment (C4):** raw vehicle positions ⋉ static GTFS routes/stops → `detroit.transit.enriched.vehicle_positions` (SQL + Terraform statements); apply + publish dims if not yet live.~~ SQL+TF in #53; live deploy via `flink-statements` Actions workflow (this cycle).
9. Streaming Agent and/or Lightning Tables on the enriched stream (competition requirement).

## Gate hardenings (from [GATE_AUDIT.md](GATE_AUDIT.md))

Larger than a one-file change; do not weaken existing checks when implementing.

10. **Hygiene job:** `tools/verify/check_hygiene.sh` scanning the **full** PR merge-base diff (not a sample) plus known sensitive paths (`.env`, `*.tfstate`, key material); wire into `run_all.sh` and `verify-gate.yml`.
11. **`MATURITY.md` + maturity-evidence check:** define levels and required evidence; fail ODPS/ODCS (or a dedicated check) when `customProperties.maturity` is set without that evidence. Today `mesh.telemetry` claims `M2` with no gate.
12. **Contracts fail-closed:** when `data-products/` (or product claims) exist, do not allow ODPS/ODCS `SKIP` via deleting all `*.odps.yaml` / `*.odcs.yaml`; treat empty discovery as FAIL if products are expected.
13. **Vendor Bitol JSON Schemas** into `tools/verify/schemas/` (still commit-pinned) so the gate does not depend on live GitHub raw fetches.
14. **Feeds protobuf decode:** parse GTFS-RT `FeedMessage` with the ingest stack; reject non-empty bogus bodies that only set a protobuf Content-Type.
15. **Terraform plan / declared↔actual in CI:** extend beyond `validate` — plan evidence and/or Confluent CLI read-back job aligned with [VERIFICATION.md](VERIFICATION.md).
16. **`GATE.md`:** short canonical map of jobs ↔ scripts ↔ STEERING claims (audit currently substitutes [GATE_AUDIT.md](GATE_AUDIT.md) because `GATE.md` was missing).

See [CYCLES.md](CYCLES.md).
