# GATE

The required GitHub status check is `verify-gate`.

`.github/workflows/verify-gate.yml` runs that check on every pull request to `main` and on every push to `main`. The job runs `tools/verify/run_all.sh`. A red push to `main` opens an `automated-revert` pull request. See [REVERTS.md](REVERTS.md). The workflow does not force-push `main`.

## Checks

| Check | Script | What a pass proves |
| --- | --- | --- |
| ODPS / ODCS | `tools/verify/check_odps_odcs.sh` | Manifests match the Bitol schemas pinned in `tools/verify/check_odps_odcs.py`. Every output port `contractId` matches an ODCS `id`. `.github/scripts/check_contracts.py` then enforces the claimed level in [MATURITY.md](MATURITY.md). |
| Terraform | `tools/verify/check_terraform.sh` | `terraform init -backend=false` and `terraform validate` succeed in each directory that contains `.tf` files. This check does not run `terraform plan` or read Confluent. |
| DDOT feeds | `tools/verify/check_ddot_feeds.sh` | `https://www.myddotbus.com/gtfsrt/vehicles`, `/trips`, and `/alerts` return HTTP 2xx, a protobuf `Content-Type`, and a non-empty body. |
| Credential inventory | `tools/verify/check_credential_inventory.sh` | The committed key inventory matches the inputs the job can see. Without Confluent credentials and Terraform state, the script prints `SKIP` and exits 0. The separate `credential-inventory` workflow can require live inputs. |
| Teardown stage | `tools/verify/check_teardown_stage.sh` | The committed destroy set names `env-n9y8kv`, `lkc-81owqp7`, `lfcp-mvx85ox`, `lsrc-yoxm98j`, and `sa-kgmr6qm`, the cost draft matches its renderer, and `terraform-teardown.yml` uploads `terraform plan -destroy` before any apply. |

`run_all.sh` prints one `PASS`, `FAIL`, or `SKIP` line per check. Paste that summary into the pull request description. See [VERIFY.md](VERIFY.md).

## Maturity evidence

`check_contracts.py` reads `customProperties.maturity` on each ODPS manifest.

| Claim | Required evidence in the manifests |
| --- | --- |
| M1 | ODPS validates in `check_odps_odcs.py` |
| M2 | M1, plus an ODCS on every output port with `schema` and `team` |
| M3 | M2, plus a data-quality section on that ODCS |
| M4 | M3, plus `slaProperties` on that ODCS |

An input port may name a contract whose `dataProduct` is a product id claimed at M3 or M4 only.

Live flow, feed liveness, and Confluent lineage for M3 are recorded in [CYCLELOG.md](CYCLELOG.md). `check_contracts.py` does not call Confluent.

## Auto-merge protocol

1. `verify-gate` is the required status check for merges into `main`.
2. A green `verify-gate` is the signal to merge. This repository merges with a merge commit.
3. A red `verify-gate` starts a fixer cycle on that pull request.
4. The same backlog item fails the gate twice, then stop and escalate. See [CYCLES.md](CYCLES.md).
5. Branch from `main`. Do not stack pull requests.
6. A pull request that raises a product's maturity level must pass the checks for that level.

Auto-merge and the branch ruleset are GitHub settings. A workflow file cannot set them.

## Settings outside the workflow file

1. **Settings → General → Pull Requests → Allow auto-merge.** On.
2. **Branch ruleset on `main`.** Require the status check `verify-gate`.
