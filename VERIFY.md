# VERIFY — verification gate

Every pull request in this repo must state which gate checks ran and their results.

Adversarial review of what these checks do and do not prove: [GATE_AUDIT.md](GATE_AUDIT.md).

## Checks

| Check | What it proves | How to run |
| --- | --- | --- |
| **ODPS / ODCS** | Manifests validate against Bitol JSON Schemas **pinned by commit SHA** (ODPS v1.1.0, ODCS v3.2.0); every ODPS `outputPorts[]` entry has a `contractId` that matches an in-repo ODCS `id`. Claimed `customProperties.maturity` has the evidence in [MATURITY.md](MATURITY.md) (`check_contracts.py`) | `tools/verify/check_odps_odcs.sh` |
| **Container** | Every `container.yaml` matches `products/container.schema.json`, port and schema bindings resolve, and `products/CONFORMANCE.md` matches the checker | `tools/verify/check_container.sh` |
| **Assertion density** | Producers, pollers, the dispatcher, and gardener scripts satisfy a NASA Power-of-10 rule set: each function has two meaningful runtime asserts or an explicit waiver, loops over external data have a preset bound, and failures raise a specific error. Fixture modules prove the sensor flags violations and passes clean code. Dispatcher and gardener debt is grandfathered exactly; growing that list fails the pin | `tools/verify/check_assertion_density.sh` |
| **Contract lint** | ODPS/ODCS manifests pass domain rules: no topic without an owner, no schema field without a type, no PII-looking field without a classification tag, no product or contract name that uses demo/test language. Fixture manifests prove each rule | `tools/verify/check_contract_lint.sh` |
| **Terraform** | `terraform validate` passes on every Terraform root in the repo | `tools/verify/check_terraform.sh` |
| **DDOT feeds** | Named public GTFS-RT endpoints return HTTP 2xx with a protobuf `Content-Type` and a non-empty body | `tools/verify/check_ddot_feeds.sh` |
| **Materialized tables** | Mesh claims are checked by querying materialized tables: enriched row count and freshness against the raw topic, insights vehicle/alert presence (the 96-vehicle / 2-alert claim class), and row conformance to the Schema Registry subject. Fixtures prove the sensor. A live Lightning query runs when Cloud API credentials are set; otherwise the live half is `SKIP`. Iceberg is the record once Tableflow is live | `tools/verify/check_materialized_spot.sh` |

Run all practical checks:

```bash
tools/verify/run_all.sh
```

The same checks run in GitHub Actions (`.github/workflows/verify-gate.yml`) on every pull request to `main` and on every **push to `main`**. A red post-merge run opens an `automated-revert` PR (see [REVERTS.md](REVERTS.md)) — it does not force-push or commit to `main` directly.

## PR requirement

In the PR description, list each check above with `PASS`, `FAIL`, or `SKIP` (and why skipped). Do not merge on unexplained skips for checks that apply to the change.

Also include an additive **Token accounting** block when known (`tokens_in`, `tokens_out`, `model`, `est_cost_usd`) — see [CYCLELOG.md](CYCLELOG.md) and [OBSERVABILITY.md](OBSERVABILITY.md). Do not rewrite historical CYCLELOG rows.

## Test desiderata

The gate is judged by this rubric (Kent Beck's test desiderata, applied the way Ben O'Mahony's *Hardening Codebases for Agentic Engineering* applies them to mechanical sensors). A check agents cannot talk past has to earn each row. The two hardening sensors are the parts of the gate built to that standard; the older checks are scored against the same list so a gap stays visible.

| Desideratum | What the gate has to show | Assertion density and contract lint | Rest of the gate |
| --- | --- | --- | --- |
| **Isolated** | One check does not depend on another check's output or on leftover process state | Each sensor reads the tree and exits. Fixtures are not in the production scan | Terraform validate and the credential inventory do not share state. DDOT fetches are independent of each other |
| **Composable** | Any subset of checks can run | `check_assertion_density.sh` and `check_contract_lint.sh` run alone. `run_all.sh` only sequences them | Each `check_*.sh` runs alone |
| **Deterministic** | Same tree, same result, no clock and no network | AST and YAML only. The grandfather file is an exact hash pin | ODPS/ODCS schema fetch and DDOT HTTP are network calls, so those two checks are not deterministic offline |
| **Fast** | Seconds, locally, without a cluster | Both sensors finish in well under a second on this repo | Terraform init dominates. DDOT is three GETs |
| **Writable** | A new case is a small fixture, not a framework | Add a `.py` or `.odcs.yaml` under `tools/verify/fixtures/` and assert the rule id | Feed and schema checks are scripts, not fixture tables |
| **Readable** | A failure says what broke in the words the rule uses | `path:line: RULE: message` names the function or field and the repair | Bitol and feed failures name the file or URL |
| **Behavioral** | The check locks behavior, not a snapshot of incidental structure | Rules key off asserts, bounds, raised types, owners, types, and classification tags | Schema validation is behavioral for the manifest. `terraform validate` checks configuration behavior, not formatting |
| **Structure-insensitive** | Reformatting does not fail the check; only a behavior change does | Baseline keys are path + function + rule, not line numbers. Whitespace does not matter. Splitting a function can add a new density obligation, because the function boundary is the contract | YAML key order does not matter to the schema check. Line-oriented feed checks do not parse source |
| **Automated** | CI runs it on every PR and on every push to `main` | Both scripts are named checks in `tools/verify/run_all.sh`, which `.github/workflows/verify-gate.yml` runs | Same workflow |
| **Specific** | The failure names the file, the rule, and the line | `FAIL path:line: RULE_ID: message` | Schema failures name the manifest and the JSON path. They do not always name a source line |
| **Predictive** | A red check predicts a production fault, not a style nit | Unbounded external loops, generic `Exception`, untyped fields, unowned topics, and untagged PII are the faults the rules name | A non-protobuf DDOT response predicts a decoder failure. A dangling `contractId` predicts a port with no contract |
| **Inspiring** | The passing example is the code you want the next agent to copy | `tools/verify/fixtures/assertion_density/clean.py` and `fixtures/contract_lint/clean_contract.yaml`. Producers and pollers in `ingest/` follow that shape. The grandfather file is debt, not the pattern | The committed ODPS/ODCS manifests are the pattern for new products |

## Scope notes

- **ODPS / ODCS:** Scans for `*.odps.yaml` / `*.odcs.yaml` (and `.yml`). If none exist yet, the check reports `SKIP` (no manifests) — not a failure. Schema URLs are commit-pinned in `tools/verify/check_odps_odcs.py` (not branch tips). Port→contract binding is enforced when manifests exist. `tools/verify/check_odps_odcs.sh` then runs `.github/scripts/check_contracts.py`. A claimed maturity level without the evidence in [MATURITY.md](MATURITY.md) fails this check. Map of jobs to scripts: [GATE.md](GATE.md).
- **Container:** Fails when a container file is invalid or the committed gap table is stale. A `gap` row in `products/CONFORMANCE.md` is a recorded result, not a failure. The check does not call Confluent.
- **Assertion density:** Scans producers (`ingest/**/sinks/`, `tools/dimensions/publish_gtfs_dims.py`, `tools/ops_events/emit.py`), pollers (`ingest/**/poller.py` and their `__main__.py`), `tools/dispatcher/dispatch.py`, and gardener scripts (`tools/ops_events/*.py`, `.github/scripts/ops_events.py`). A meaningful `assert` is not a constant (`assert True` does not count). Waiver comments are `# assertion-waiver: <reason>` and `# error-waiver: <reason>` inside the function or handler, reason at least 24 characters and not a placeholder. Loop bounds are structural (`range(CAP)`, `seq[:CAP]`, a fixed collection, or `assert len(...) <= CAP` immediately before or inside the loop). `CAP` is a positive integer or an `UPPER_SNAKE` name. Do not run these processes under `python -O`; that strips the asserts. `tools/verify/assertion_density_baseline.txt` is an exact grandfather of current dispatcher and gardener violations. Its hash is pinned by `BASELINE_SHA256` in the checker. Adding a row fails the pin. Producers and pollers are not in that file.
- **Contract lint:** Scans `*.odps.yaml` / `*.odcs.yaml` (and `.yml`) except `tools/verify/fixtures/`. Fixture files use a plain `.yaml` suffix so the Bitol schema check does not treat intentional violations as products. Topic means `physicalType: topic`, a server with `type: kafka`, or a custom property named `kafkaTopic` / `intendedKafkaTopic` / `topic` whose value is a dotted topic name. Owner means `team.members[].role: owner` or an `owner` field on the topic or an ancestor. PII-looking names include email, phone, address, ssn, password, and the same tokens in `snake_case` or `camelCase`. Demo/test language is the words demo, test, sample, placeholder, dummy, and fake — not substrings, so "contest" and "latest" pass. If no manifests exist, the check reports `SKIP`.
- **Terraform:** Finds directories that contain `.tf` files, runs `terraform init -backend=false` then `terraform validate`. Requires the Terraform CLI. Does **not** run `plan` or Confluent read-backs (see [GATE_AUDIT.md](GATE_AUDIT.md) / [VERIFICATION.md](VERIFICATION.md)).
- **DDOT feeds:** HTTP GET against:
  - `https://www.myddotbus.com/gtfsrt/vehicles`
  - `https://www.myddotbus.com/gtfsrt/trips`
  - `https://www.myddotbus.com/gtfsrt/alerts`
  
  Pass requires 2xx **and** `Content-Type` containing `protobuf` **and** body size > 0. HTML or empty 200 responses fail.
- **Materialized tables:** `tools/verify/test_materialized_spot.py` runs offline. It loads the 96-vehicle / 2-alert rows from `tools/verify/fixtures/materialized_spot/claim_96_2.py` and the committed Avro and JSON schemas. The shell then runs `tools/verify/check_materialized_spot.py`, which POSTs a Lightning `SELECT *` when `CONFLUENT_CLOUD_API_KEY` is set and writes `artifacts/verify-confluent/materialized-spot/proof.json`. No key prints `SKIP:` and exits 0. `MATERIALIZED_SPOT_REQUIRE_LIVE=1` fails that skip. Counts are client-side because Lightning SQL has no `COUNT`. A result at the 5000-row cap fails closed. The raw topic is not a Lightning Table; the live check reads it with `BOOTSTRAP_SERVERS` plus the cluster API key when the Lightning query says the table is absent. Schema conformance GETs the registered subject when `SCHEMA_REGISTRY_API_KEY`, `SCHEMA_REGISTRY_API_SECRET`, and `SCHEMA_REGISTRY_ENDPOINT` are set. Iceberg is queried only when the customer bucket path is configured; otherwise the live output says `NOT_LIVE` and Lightning stays the current-state surface. A Lightning response that names changelog mode `retract` fails as `CHANGELOG_MODE`. Append and upsert are the modes a table query can use. The enriched stream is declared upsert in `flink/sql/03_enrich_vehicle_positions.sql`. The Messages view of the topic is not a passing result. Recipe: `.cursor/skills/verify-confluent/features/materialized-spot-checks.md`.
