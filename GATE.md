# GATE — verification and auto-merge

The GitHub Actions workflow `.github/workflows/verify-gate.yml` is the executable verification gate. Its required status check is named **`verify-gate`**.

## Checks

| Job | What it proves |
| --- | --- |
| **contracts** | If `data-products/` has ODPS/ODCS YAML: validate against pinned Bitol JSON Schemas; enforce [MATURITY.md](MATURITY.md) evidence for claimed levels (M1+ schema-valid; M2+ ODCS on every output port with schema+ownership; M3+ data-quality in ODCS; composites may only bind M3+ inputs) |
| **terraform** | If `terraform/` exists: `terraform init -backend=false` then `terraform validate` |
| **feeds** | DDOT GTFS-RT endpoints (`/vehicles`, `/trips`, `/alerts`) return HTTP 200 after retries |
| **hygiene** | PR diff has no common secret patterns (API keys, tokens, private keys) |

Absent directories or files skip with a notice (not a failure), except unevidenced maturity claims.

## Auto-merge protocol

1. **`verify-gate`** is the required status check for merges into `main`.
2. Every agent PR enables GitHub auto-merge (**merge commit**) when opened.
3. A **green** gate merges the PR with no human tap.
4. A **red** gate starts a fixer cycle instead.
5. **Stacked PRs are forbidden** — always branch from `main`. Stacked PRs cannot be merged through the API or auto-merge.
6. No PR may raise a product's maturity level without the gate checks for that level passing ([MATURITY.md](MATURITY.md)).

## PR description

List each gate check with `PASS`, `FAIL`, or `SKIP` (and why skipped).

## Settings that cannot ship in a PR

Toggle these in GitHub (not via workflow files):

1. **Settings → General → Pull Requests → Allow auto-merge** — ON
2. **Branch ruleset on `main`** — require the `verify-gate` status check before merging
