# VERIFY — verification gate

Every pull request in this repo must state which gate checks ran and their results.

## Checks

| Check | What it proves | How to run |
| --- | --- | --- |
| **ODPS / ODCS** | Manifests and contracts validate against Bitol's published JSON Schemas (ODPS v1.1.0, ODCS v3.x) | `tools/verify/check_odps_odcs.sh` |
| **Terraform** | `terraform validate` passes on every Terraform root in the repo | `tools/verify/check_terraform.sh` |
| **DDOT feeds** | Named public GTFS-RT endpoints respond over HTTP | `tools/verify/check_ddot_feeds.sh` |

Run all practical checks:

```bash
tools/verify/run_all.sh
```

The same checks run in GitHub Actions (`.github/workflows/verify-gate.yml`) on every pull request to `main` and on every **push to `main`**. A red post-merge run opens an `automated-revert` PR (see [REVERTS.md](REVERTS.md)) — it does not force-push or commit to `main` directly.

## PR requirement

In the PR description, list each check above with `PASS`, `FAIL`, or `SKIP` (and why skipped). Do not merge on unexplained skips for checks that apply to the change.

Also include an additive **Token accounting** block when known (`tokens_in`, `tokens_out`, `model`, `est_cost_usd`) — see [CYCLELOG.md](CYCLELOG.md) and [OBSERVABILITY.md](OBSERVABILITY.md). Do not rewrite historical CYCLELOG rows.

## Scope notes

- **ODPS / ODCS:** Scans for `*.odps.yaml` / `*.odcs.yaml` (and `.yml`). If none exist yet, the check reports `SKIP` (no manifests) — not a failure.
- **Terraform:** Finds directories that contain `.tf` files, runs `terraform init -backend=false` then `terraform validate`. Requires the Terraform CLI.
- **DDOT feeds:** HTTP GET (or HEAD fallback) against:
  - `https://www.myddotbus.com/gtfsrt/vehicles`
  - `https://www.myddotbus.com/gtfsrt/trips`
  - `https://www.myddotbus.com/gtfsrt/alerts`
