# VERIFY — verification gate

Every pull request in this repo must state which gate checks ran and their results.

Adversarial review of what these checks do and do not prove: [GATE_AUDIT.md](GATE_AUDIT.md).

## Checks

| Check | What it proves | How to run |
| --- | --- | --- |
| **ODPS / ODCS** | Manifests validate against Bitol JSON Schemas **pinned by commit SHA** (ODPS v1.1.0, ODCS v3.2.0); every ODPS `outputPorts[]` entry has a `contractId` that matches an in-repo ODCS `id`. Claimed `customProperties.maturity` has the evidence in [MATURITY.md](MATURITY.md) (`check_contracts.py`) | `tools/verify/check_odps_odcs.sh` |
| **Container** | Every `container.yaml` matches `products/container.schema.json`, port and schema bindings resolve, and `products/CONFORMANCE.md` matches the checker | `tools/verify/check_container.sh` |
| **Terraform** | `terraform validate` passes on every Terraform root in the repo | `tools/verify/check_terraform.sh` |
| **DDOT feeds** | Named public GTFS-RT endpoints return HTTP 2xx with a protobuf `Content-Type` and a non-empty body | `tools/verify/check_ddot_feeds.sh` |

Run all practical checks:

```bash
tools/verify/run_all.sh
```

The same checks run in GitHub Actions (`.github/workflows/verify-gate.yml`) on every pull request to `main` and on every **push to `main`**. A red post-merge run opens an `automated-revert` PR (see [REVERTS.md](REVERTS.md)) — it does not force-push or commit to `main` directly.

## PR requirement

In the PR description, list each check above with `PASS`, `FAIL`, or `SKIP` (and why skipped). Do not merge on unexplained skips for checks that apply to the change.

Also include an additive **Token accounting** block when known (`tokens_in`, `tokens_out`, `model`, `est_cost_usd`) — see [CYCLELOG.md](CYCLELOG.md) and [OBSERVABILITY.md](OBSERVABILITY.md). Do not rewrite historical CYCLELOG rows.

## Scope notes

- **ODPS / ODCS:** Scans for `*.odps.yaml` / `*.odcs.yaml` (and `.yml`). If none exist yet, the check reports `SKIP` (no manifests) — not a failure. Schema URLs are commit-pinned in `tools/verify/check_odps_odcs.py` (not branch tips). Port→contract binding is enforced when manifests exist. `tools/verify/check_odps_odcs.sh` then runs `.github/scripts/check_contracts.py`. A claimed maturity level without the evidence in [MATURITY.md](MATURITY.md) fails this check. Map of jobs to scripts: [GATE.md](GATE.md).
- **Container:** Fails when a container file is invalid or the committed gap table is stale. A `gap` row in `products/CONFORMANCE.md` is a recorded result, not a failure. The check does not call Confluent.
- **Terraform:** Finds directories that contain `.tf` files, runs `terraform init -backend=false` then `terraform validate`. Requires the Terraform CLI. Does **not** run `plan` or Confluent read-backs (see [GATE_AUDIT.md](GATE_AUDIT.md) / [VERIFICATION.md](VERIFICATION.md)).
- **DDOT feeds:** HTTP GET against:
  - `https://www.myddotbus.com/gtfsrt/vehicles`
  - `https://www.myddotbus.com/gtfsrt/trips`
  - `https://www.myddotbus.com/gtfsrt/alerts`
  
  Pass requires 2xx **and** `Content-Type` containing `protobuf` **and** body size > 0. HTML or empty 200 responses fail.
