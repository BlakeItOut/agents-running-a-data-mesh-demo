# GATE_AUDIT — adversarial review of the verification gate

Audit date: **2026-12-12**. Scope: `.github/workflows/verify-gate.yml`, `VERIFY.md`, `tools/verify/*`, claims in `STEERING.md`. Requested peers **`GATE.md`** and **`MATURITY.md`** are **not in the tree** (searched root + GitHub default branch).

## Executive verdict

The CI “gate” is a **single job** (`verify`) that runs three scripts via `tools/verify/run_all.sh`. It does **not** implement four jobs named contracts / terraform / feeds / hygiene. Against STEERING’s “contracts first / prove the real artifact / human out of the loop when green,” the gate is **partially real**: Bitol schema validation and DDOT HTTP checks can fail loudly, but several STEERING claims are **unenforced**, and at least one path lets the gate **soft-pass** work it should reject.

**Exploit success:** yes — before the one-file hardenings in this PR, a schema-minimal ODPS claiming `maturity: M9` with **no ports/contracts** got `PASS`. Deleting all manifests turned contracts into `SKIP` with exit 0. An ODPS with a dangling `contractId` also `PASS`ed. After hardenings, the no-ports and dangling-`contractId` exploits **FAIL**; manifest-deletion `SKIP` and maturity-without-evidence remain open (BACKLOG).

---

## Map: requested jobs → actual surface

| Requested job | Actual artifact | STEERING / VERIFY claim | Reality |
| --- | --- | --- | --- |
| **contracts** | `check_odps_odcs.sh` → `check_odps_odcs.py` | Bitol ODPS v1.1.0 / ODCS validation; every product has ODCS on its ports | Schema validate runs; port→contract binding **added in this PR**; maturity evidence **not** checked; empty tree → `SKIP` |
| **terraform** | `check_terraform.sh` | Declared ↔ actual; plan as change gate | Only `terraform init -backend=false` + `validate`. No plan artifact, no Confluent CLI/MCP read-back |
| **feeds** | `check_ddot_feeds.sh` | Named GTFS-RT endpoints respond | Was status-only 2xx; **this PR** requires protobuf `Content-Type` + non-empty body. Still no protobuf parse |
| **hygiene** | *(missing)* | RISK checklist: no secrets in tree/PR | **No script, no workflow step.** Diff is never scanned |
| **maturity-evidence** | *(missing)* | Product `customProperties.maturity` (e.g. `M2` on `mesh.telemetry`) | **No `MATURITY.md`, no checker.** Claims do not block |

---

## Job findings

### 1. Contracts (ODPS / ODCS)

**Severity:** High (pre-fix) → Medium (residual)

**What it actually proves**

- Discovers `*.odps.yaml|yml` and `*.odcs.yaml|yml` under the repo (skips `.git`).
- Downloads Bitol JSON Schemas and runs `Draft201909Validator`.
- Empty / null YAML → **FAIL** (loud).
- After this PR: schemas are fetched from **commit-pinned** URLs; every ODPS `outputPorts[]` must have a `contractId` that matches an ODCS `id` in-tree.

**What STEERING / VERIFY claim beyond that**

- “Validated against Bitol's official schemas” and “pinned” versioning.
- “Every product is an ODPS … with ODCS contracts on its ports.”

**Evidence**

- Pre-fix URLs used `.../main/schema/odps-json-schema-v1.1.0.json` and `.../odcs-json-schema-v3.2.0.json` — versioned **filenames** on the **movable `main` branch**, not commit pins.
- `referencing` is listed in `requirements.txt` but unused; Bitol schemas’ `$ref`s are all in-document (`#/$defs/...`), so validation still exercises defs.
- Live exploit (scratch files under `data-products/`, deleted after):

| Fixture | Pre-fix | Post-fix |
| --- | --- | --- |
| Empty `*.odps.yaml` | FAIL | FAIL |
| Minimal ODPS + `maturity: M9`, no ports | **PASS** | **FAIL** (no `outputPorts`) |
| ODPS `contractId` → missing ODCS id | **PASS** | **FAIL** (unresolved binding) |
| Broken content as `*.odps.yaml.disabled` | ignored | ignored |
| Rename/hide all manifests | **SKIP rc=0** | **SKIP rc=0** |

**Exploit / gap**

1. **Soft-pass by deletion:** remove all manifests → contracts `SKIP` → `run_all.sh` can still exit 0.
2. **Extension escape:** only the four suffixes are scanned; `foo.odps.yaml.bak` never validated.
3. **Maturity theater:** `customProperties.maturity: M2` on `mesh.telemetry` has **no evidence gate** (`MATURITY.md` absent).
4. **Schema availability flake:** fetch failure fails the job (loud) but CI depends on GitHub raw at runtime (vendoring still BACKLOG).

**Recommended fix**

- Done (this PR, one file): commit-pin schema URLs; enforce port `contractId` → ODCS `id`.
- BACKLOG: fail-closed when `data-products/` exists but manifests were removed; vendor schemas; add `MATURITY.md` + evidence checker; optionally scan `*.yaml` under `data-products/` for mis-named contracts.

---

### 2. Terraform

**Severity:** Medium

**What it actually proves**

- Every directory containing `*.tf` gets `terraform init -backend=false` and `terraform validate`.
- Missing Terraform CLI → **FAIL** (loud). No `.tf` → `SKIP`.

**What STEERING claims**

- “Declared state ↔ actual state” via Terraform + Confluent CLI/MCP.
- Plan is the change gate before apply (`VERIFICATION.md` / RISK).

**Evidence**

- `check_terraform.sh` never runs `plan`, never calls `confluent`, never reads MCP.
- CI job always runs this check even when the PR does not touch `.tf` (stricter than RISK’s “if the unit touches `.tf`,” not weaker).

**Exploit / gap**

- Invalid **intent** that still **typechecks** (wrong topic name, destructive plan) passes validate.
- Drift vs live Confluent is invisible to this gate.

**Recommended fix**

- BACKLOG: optional `terraform plan -refresh=false` in CI with cloud credentials where policy allows; separate declared↔actual job using CLI read-backs (already described in `VERIFICATION.md`, not wired to `verify-gate`).

---

### 3. Feeds (DDOT GTFS-RT)

**Severity:** Medium (pre-fix) → Low (residual)

**What it actually proves (pre-fix)**

- HTTP GET; success iff status matches `^2`. Unreachable → FAIL. VERIFY’s “HEAD fallback” was **not implemented**.

**Evidence**

- Live endpoints return `Content-Type: application/x-google-protobuf` with non-empty bodies.
- Substituting any 2xx HTML URL (e.g. `https://example.com`) would have **PASS**ed the old check.

**Exploit / gap**

- Degraded origin serving empty 200 or HTML error page with 200 → false PASS (pre-fix).
- Still no GTFS-RT `FeedMessage` decode; a non-empty bogus protobuf-labelled body could pass.

**Recommended fix**

- Done (this PR, one file): require `content-type` containing `protobuf` and `bytes > 0`.
- BACKLOG: decode with the same protobuf stack as `ingest/ddot_gtfsrt` and require `entity` count ≥ 0 / header present.

---

### 4. Hygiene

**Severity:** High (missing control)

**What it actually proves**

- Nothing. No job, no script under `tools/verify/`, no workflow step.

**What docs imply**

- RISK per-cycle checklist item 8: “No keys, credentials, or `.env` contents in the tree or PR body.”
- STEERING: “No secrets in the repo, ever.”
- VERIFY table omits hygiene entirely.

**Evidence**

- `run_all.sh` only lists ODPS/ODCS, Terraform, DDOT feeds.
- `rg` over `.github/workflows` shows secret *usage* for Confluent workflows, not a PR-diff secret scan.

**Exploit / gap**

- A PR can introduce `.env`, API keys, or `tfstate` fragments and still get a green `verify-gate` if the three scripts pass.
- There is no “sample vs whole diff” question — **the scan does not run at all**.

**Recommended fix**

- BACKLOG: add `tools/verify/check_hygiene.sh` that scans the **full** merge-base diff (and tracked sensitive paths), wire into `run_all.sh` + workflow; fail on high-entropy/credential patterns and known filenames (`.env`, `*.tfstate`). Do not sample.

---

### 5. Maturity-evidence (requested; not a job)

**Severity:** High (missing control)

**What it actually proves**

- Nothing automated.

**Evidence**

- `data-products/telemetry/mesh.telemetry.odps.yaml` sets `customProperties.maturity: M2`.
- No `MATURITY.md`, no evidence path convention, no checker in `tools/verify/`.
- Schema validation accepts arbitrary maturity strings (custom property).

**Exploit / gap**

- Any product can claim `M9` (or `M2`) without evidence; gate stays green if Bitol + bindings pass.

**Recommended fix**

- BACKLOG: author `MATURITY.md` (level definitions + required evidence artifacts), then a verify step that fails when `maturity` is set without the matching evidence files/links.

---

## Workflow wrapper notes (`verify-gate.yml`)

- One job, not four parallel jobs — a red contracts check still fails the workflow only via final `Enforce gate result` using `gate_rc`.
- The `Run verification gate` step **always `exit 0`** so telemetry can emit; `Enforce gate result` re-exits with `gate_rc`. Telemetry must not flip pass/fail (matches `OBSERVABILITY.md`). This pattern is sound **if** `gate_rc` is always written; an empty `gate_rc` fails under `set -u` / `exit ""` (fails closed).
- No path was found where a failed `run_all.sh` is reported green while Enforce runs.

---

## Fixes shipped in this PR (strengthen only)

| File | Change |
| --- | --- |
| `tools/verify/check_odps_odcs.py` | Commit-pin Bitol schema URLs; require ODPS `outputPorts` + resolvable `contractId` |
| `tools/verify/check_ddot_feeds.sh` | Require protobuf Content-Type and non-empty body |
| `VERIFY.md` | Align docs with pinned schemas + stricter feed check |
| `BACKLOG.md` | Larger gaps filed as ordered follow-ups |

---

## Residual exploit scorecard

| Attack | Still succeeds? |
| --- | --- |
| Minimal ODPS, no ports, fake maturity | **No** (binding fail) |
| Dangling `contractId` | **No** |
| Delete all manifests → SKIP soft-pass | **Yes** |
| Claim `maturity: M2` with no evidence | **Yes** |
| Commit secrets without touching ODPS/TF/feeds | **Yes** (no hygiene) |
| HTML/empty 200 on DDOT URLs | **No** (content-type/bytes) |
| Non-protobuf bytes labelled as protobuf | **Yes** (parse not required yet) |
| Terraform that validates but drifts from cloud | **Yes** |
