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

See [CYCLES.md](CYCLES.md).
