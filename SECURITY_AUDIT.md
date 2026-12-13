# SECURITY_AUDIT — credential & exposure surface

**Audit date:** 2026-12-12  
**Scope:** full git history, GitHub Actions workflow code, Actions run logs, Terraform state artifacts, Confluent/GitHub secret inventory reconciliation.  
**Constraint honored:** no credentials were created, rotated, revoked, or rewritten by this audit. Secret **values are never reproduced** here — only run/file evidence and public key ids / secret **names**.

Repeatable check: `tools/verify/check_credential_inventory.py` (+ `.github/workflows/credential-inventory.yml`).

---

## Executive findings

| ID | Severity | Finding |
| --- | --- | --- |
| E1 | **Critical** | Terraform apply run **#5** (`48923668433`) printed a service-account Kafka API key **`spec.secret`** (64-char value) inside a Confluent `ApiKey` JSON blob embedded in the provider error line. |
| E2 | **High** | Workflow artifact `terraform-state` stores plaintext `cluster_admin_api_secret` / `flink_api_secret` (and key ids). Anyone with `actions:read` on the repo can download it. |
| E3 | **High** | Orphan Confluent API key id **`E2KJSQQ3OUCJJVYN`** appears in run `#5` error text but in **no** retained `terraform-state` artifact — likely created during the failed apply and left unmanaged. |
| E4 | **Medium** | Local-state-via-artifact design (contest constraint) makes secret-bearing state a standing exposure surface for every plan/apply/flink/ingest workflow. |
| E5 | **Low** | Workflow `permissions:` blocks are narrowly scoped (`contents:read` + `actions:read` or `pull-requests:read`) — **not** overly broad. |
| E6 | **Info** | Git history scan found **no** committed `.env`, `*.tfstate`, PEM private keys, or hardcoded Confluent secret assignments. |
| E7 | **Info** | PR `#52` runner pattern (load keys from state, `::add-mask::`, scrub temp files, avoid writing secrets to `GITHUB_ENV`) is sound for *log* hygiene; it does not mitigate E1/E2. |

---

## 1. Actions log exposure (credential-shaped material)

All `terraform` workflow runs (#1–#6) and all `flink-statements` runs (#1–#12) had job logs downloaded and scanned for:

- escaped/raw `"secret":"<value>"` inside ApiKey JSON
- URL-embedded `user:password@`
- unmasked Terraform `secret = "..."` assignments
- `Kafka API Key "<ID>"` references

### Confirmed exposure

| Evidence | Detail |
| --- | --- |
| Workflow | `terraform` |
| Run number | **#5** |
| Run id | **`48923668433`** |
| Job id | **`150468753094`** (`terraform-apply`) |
| Approx. log line | **L678** (apply step error; line length ≈ 1864) |
| What leaked | Confluent IAM `ApiKey` resource JSON in `raw error body`, including **`spec.secret`** with **value_len=64** |
| Also present | Kafka API key **id** `E2KJSQQ3OUCJJVYN` (quoted twice in the error) |
| Resource context | `confluent_api_key.detroit_transit_admin` (`main.tf` ≈ line 54) |
| Timestamp (UTC) | `2026-12-12T03:13:41Z` (US evening 2026-12-11) |

No other scanned run log contained an ApiKey `spec.secret` payload. Successful apply run **#6** (`48924942512`) created managed key id `2QBKV3VUSK5LVVLT` without embedding a secret in the error path.

### Related log hygiene (not value leaks)

- Plan output correctly shows `secret = (sensitive value)` markers.
- Repo secrets mapped into env appear as `***` in Actions logs.
- `ingest-pollers` / `flink-statements` use `::add-mask::` after loading state-derived keys.

---

## 2. Workflow code review (secret-handling mistakes)

| File | Observation | Risk |
| --- | --- | --- |
| `.github/workflows/terraform.yml` | Uploads `terraform.tfstate` (+ backup) as artifact `terraform-state` after plan/apply; retention 14 days; `overwrite: true` | **E2** — secret-bearing artifact |
| `.github/workflows/terraform.yml` | Apply deliberately avoids dumping sensitive outputs to the job summary; only non-sensitive ids | Good |
| `.github/workflows/terraform.yml` | On apply failure, provider stderr is teed to the log unmodified | **E1** enabler |
| `.github/workflows/flink-statements.yml` | Same state artifact upload; PR `#52` loaders + mask + scrub | **E2** persists; log pattern good |
| `.github/workflows/ingest-pollers.yml` | Downloads state; masks Kafka key/secret; does not put secrets in `GITHUB_ENV` | Good pattern |
| `.github/workflows/terraform-teardown.yml` | Same state artifact dependency + upload | **E2** |
| `.github/workflows/verify-gate.yml` | Optional `OTEL_EXPORTER_OTLP_*` secrets; uploads non-secret telemetry artifact | Low |
| All of the above | `permissions` limited to read scopes | **E5** — OK |

No workflow uses `permissions: write-all`, `contents: write`, or `secrets: write`.

---

## 3. Git history

- No commits added `*.tfstate`, `.env` (real), `*.pem`, or credential files.
- Mentions of `CONFLUENT_CLOUD_API_*` are documentation / workflow references / `.env.example` placeholders.
- A historical `verify-gate` revision contained a **secret-scanning regex** (including `BEGIN … PRIVATE KEY`); that is pattern text, not a private key.
- `.gitignore` correctly excludes `.env`, `*.tfstate`, `.terraform/`.

---

## 4. Inventory reconciliation

### 4.1 Confluent API keys (from `terraform-state` artifacts — ids only)

Latest examined state: artifact from flink/terraform runs at serial **40**.

| Role | Terraform address | Key id | Display name |
| --- | --- | --- | --- |
| Cluster admin (Kafka) | `confluent_api_key.detroit_transit_admin` | `2QBKV3VUSK5LVVLT` | `detroit-transit-cluster-admin-api-key` |
| Flink statement manager | `confluent_api_key.flink_statement_manager` | `LRWVISD5ALNGF5I2` | `detroit-transit-cluster-flink-api-key` |

Sensitive outputs present in state (lengths only): `cluster_admin_api_secret` / `flink_api_secret` each **str_len=64**.

**Orphan / unexpected**

| Key id | Evidence | Status |
| --- | --- | --- |
| `E2KJSQQ3OUCJJVYN` | Run `48923668433` error; **absent** from all 17 retained `terraform-state` artifacts | **Unexpected / orphan candidate** — revoke in Confluent Console (not allowlisted) |

Account-level **Cloud API keys** (the ones stored as GitHub secrets) could not be listed from this audit agent (no cloud credentials in the agent environment; GitHub Apps token cannot read secret values). After merge, run Actions → `credential-inventory` to list live IAM API keys (ids/names only) and register the intended control-plane key id(s) in `tools/verify/credential_inventory.expected.json` → `cloud_control_plane_ids`.

### 4.2 GitHub repo secrets (names only)

**Expected by workflow code**

| Name | Required? | Referenced by |
| --- | --- | --- |
| `CONFLUENT_CLOUD_API_KEY` | yes | `terraform.yml`, `terraform-teardown.yml`, `flink-statements.yml`, `credential-inventory.yml` |
| `CONFLUENT_CLOUD_API_SECRET` | yes | same |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | optional | `verify-gate.yml` |
| `OTEL_EXPORTER_OTLP_HEADERS` | optional | `verify-gate.yml` |
| `INVENTORY_GITHUB_TOKEN` | optional | `credential-inventory.yml` (secrets:read / admin) |

**Actual list:** `gh secret list` / Actions Secrets API returned **HTTP 403** for this agent's GitHub App token (`Resource not accessible by integration`).  

**Presence evidence (not a full list):** terraform / flink workflows pass the “Require Confluent Cloud secrets” step and successfully call the Confluent provider — so the two `CONFLUENT_CLOUD_API_*` secrets exist and are non-empty. Orphan GitHub secret **names** cannot be proven without `INVENTORY_GITHUB_TOKEN` or a human admin export.

### 4.3 What Terraform / workflows expect vs live

| Source | Expects | Live observation |
| --- | --- | --- |
| Terraform resources | 2 managed API keys (admin + flink when enabled) | State serial 40 holds exactly those two ids above |
| GitHub Actions | Cloud API key/secret repo secrets | Present (behavioral proof) |
| Failed apply #5 | N/A | Extra key id `E2KJSQQ3OUCJJVYN` not in state → **orphan flag** |
| Account Cloud API keys | 1+ org-level keys for Terraform | **Not listed in this run** — inventory workflow backlog |

---

## 5. Repeatable check (codified)

| Path | Purpose |
| --- | --- |
| `tools/verify/credential_inventory.expected.json` | Allowlist of GitHub secret **names** + Confluent key **ids** / display names |
| `tools/verify/check_credential_inventory.py` | Live reconcile; prints names/ids only; fails on unregistered SA keys / secrets |
| `tools/verify/check_credential_inventory.sh` | Wrapper (PR `#52` state path discovery) |
| `.github/workflows/credential-inventory.yml` | `workflow_dispatch` + weekly cron; loads state artifact; `--require-live` |
| `tools/verify/run_all.sh` | Includes inventory as soft check (SKIP without live inputs) |

```bash
# Local soft check (SKIP without creds/state)
tools/verify/check_credential_inventory.sh

# Actions (after merge)
gh workflow run credential-inventory.yml
```

---

## 6. Remediations **not** performed (see BACKLOG.md)

This PR only audits and codifies detection. Credential rotation, revocation, artifact deletion, and workflow hardening that change live secrets or break the contest local-state pattern are left as **HUMAN** / follow-up backlog items **#23–#28** (Security remediations section).
