# Verification: declared vs actual Confluent state

This project treats Confluent Cloud as **declarative infrastructure**. Three complementary views make the setup checkable before any change lands.

## 1. Declared state — Terraform

Source of truth: `terraform/*.tf`.

| Declared resource | Expected identity |
| --- | --- |
| Environment | `detroit-transit-mesh` |
| Kafka cluster | `detroit-transit-cluster` |
| Flink compute pool | `detroit-transit-flink-pool` |
| Topics | `detroit.transit.raw.vehicle_positions`, `detroit.transit.enriched.vehicle_positions`, `detroit.transit.service_alerts`, `detroit.transit.data_products` |

**Gate:** always run a plan and review it before apply.

```bash
cd terraform
terraform init
terraform validate
terraform plan -out=tfplan
# Review: creates / changes / destroys
# Only then: terraform apply tfplan
```

- Empty plan after a successful apply ⇒ declared state matches Terraform's last known remote state.
- Non-empty plan ⇒ **diff before any change**; do not apply until the diff is intentional.
- Agents must not `terraform apply` without an explicit human request (see `.cursor/skills/confluent-terraform`).

## 2. Actual state — Confluent CLI (reads)

CLI reads confirm what exists in the cloud account, independent of local state files:

```bash
confluent environment list
confluent kafka cluster list
confluent kafka topic list
confluent flink compute-pool list
```

Compare display names and topic names to the table above. Mismatches mean either drift (manual Console/CLI edits), wrong environment context, or Terraform not yet applied.

Prefer describe/list/consume-with-limits over create/update/delete. Mutating via CLI bypasses the plan gate and breaks the declarative picture.

## 3. Agent-facing actual state — Confluent MCP

`.cursor/mcp.json` launches [`@confluentinc/mcp-confluent`](https://github.com/confluentinc/mcp-confluent) with `.cursor/mcp-confluent.yaml`. Credentials and endpoints are `${ENV_VAR}` placeholders filled from the developer environment (see README).

Use MCP tools for **inspection** (topics, cluster metadata, Flink statements, environments) while working in Cursor / Grok Build. Prefer read-only usage for verification; treat mutating MCP tools like unreviewed CLI changes.

Together:

```
Terraform plan  →  what *would* change in declared state
CLI / MCP reads →  what *is* in the account right now
Diff those      →  approve, then apply the reviewed plan only
```

## Suggested verification loop

1. `terraform plan` — expect no unexpected destroys; note creates if greenfield.
2. After apply: `terraform output quick_start_info` — capture ids/endpoints into local `.env` (gitignored).
3. CLI: `topic list` and `flink compute-pool list` match outputs.
4. MCP: list topics / describe cluster from the IDE agent session.
5. Before the next infra PR: plan again; attach or paste the non-sensitive plan summary in the PR.

## What this does *not* replace

- Schema Registry subject evolution and Streaming Agent DDL still need their own reviews once added.
- Cost controls (`terraform destroy`, pausing Flink statements) remain a human responsibility.
- Secrets must never appear in plan pasted to tickets without redaction; use `terraform output` locally, not in chat logs.

## pstack: prove-it-works on this stack

This repo vendors [pstack](https://github.com/cursor/plugins/tree/main/pstack) (Lauren Tan / poteto, MIT) under `.cursor/skills/`, including **`principle-prove-it-works`** and **`principle-sequence-verifiable-units`**. Mapped onto Confluent:

| pstack idea | This repo |
| --- | --- |
| Prove against the **real artifact**, not a proxy | Live Confluent Cloud (and Terraform's view of it) — not "HCL looks right" or "CI was green" |
| **Terraform plan** | **Declared state** — what we intend; the diff gate before apply |
| **Confluent CLI / MCP reads** | **Actual state** — what exists in the account right now |
| **`verify-confluent` skill** | **The gate every change passes through** — feature map under `.cursor/skills/verify-confluent/features/` |

**Rule:** an agent may not claim Confluent work is done unless it cites evidence from `verify-confluent` (validate/plan output, CLI read-back, or MCP query). A successful `terraform apply` or a green build is a proxy and does **not** satisfy prove-it-works here.

Sequence work as verifiable units (plan → apply only when approved → CLI/MCP confirm topics/pool → next unit). See `.cursor/skills/verify-confluent/SKILL.md` and `.cursor/skills/pstack-NOTICE.md`.

For the `mesh.telemetry` data product, use `.cursor/skills/verify-mesh-telemetry/` the same way: ODPS/ODCS validation and a live JSONL emit are proof; editing the manifest is not. Swarm/arena modes stay forbidden until the relevant `verify-*` skill exists and is green — see `STEERING.md`.

## Independent verification — Streamhouse build, Sun Dec 13 2026

Verifier role, `cost_class: operating`. Evidence and verdicts only: no builder code was changed and nothing was merged. Targets:

- the Lightning Table build ([PR #80](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/80), launched by the dispatcher)
- the Detroit Transit Live Streaming Agent build ([PR #87](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/87), merged 14:37:45Z by the Cursor app)
- the dispatcher ([PR #78](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/78), [DISPATCHER.md](DISPATCHER.md))

Live identities: env `env-n9y8kv` (`detroit-transit-mesh`), cluster `lkc-81owqp7`, Flink pool `lfcp-mvx85ox`. All times are UTC.

**Method.** The verifier VM has no Confluent CLI or MCP session. Live state comes from two independent sources:

1. The repo's credentialed Actions runs (reconcile, flink-statements, ingest-pollers, lightning-table): their logs and downloaded artifacts.
2. A direct **read-only** pass at 14:39–14:42Z, using the Flink and cluster-admin keys in the newest `terraform-state` artifact (16678817591). This is the same pattern `streaming-agent.yml` and `load_flink_env_from_tfstate.py` use. It made only Flink Statements API `GET` calls and Kafka watermark reads and consumes, under a throwaway consumer group with no commits. No secret was printed or committed, and the files were deleted after use.

Side finding for [SECURITY_AUDIT.md](SECURITY_AUDIT.md): any token with Actions read access can pull live Flink and Kafka admin secrets from that artifact. That is how both the builder and this verifier reached the cluster.

Verdicts:

- **PROVEN**: a live artifact shows it.
- **PARTIAL**: part of the claim is shown live.
- **UNPROVEN**: no live artifact either way.
- **CONTRADICTED**: a live artifact shows the opposite.
- **ABSENT**: the thing does not exist.

### Streaming Agent / Lightning Table builds

| # | Claim | Verdict | Evidence |
| --- | --- | --- | --- |
| S1 | A Confluent Streaming Agent exists and runs on the enriched stream (PR #87) | **PROVEN** | Statements API read at 14:39:33Z on `lfcp-mvx85ox`: `detroit-transit-create-live-agent` (`CREATE AGENT detroit_transit_live_agent USING MODEL detroit_transit_llm …`) COMPLETED; `detroit-transit-create-llm-model` COMPLETED (`Model 'detroit_transit_llm' exists`); `detroit-transit-insight-input-copy`, `detroit-transit-live-insights`, `detroit-transit-live-alert-insights` all **RUNNING**. This matches the PR #87 table exactly. Pool totals: 20 statements (3 RUNNING, 16 COMPLETED, 1 FAILED: the builder's `detroit-transit-tumble-probe`, a parse error, left behind). |
| S2 | The agent produces real output | **PROVEN** | 122 decoded records on `detroit.transit.insights` (high watermark 125). All have `agent_status=SUCCESS`, with model JSON in `response` (e.g. route 43 Schoolcraft `steady`, route 39 Puritan `headway_gap`). Signals: `headway_gap` 53, `steady` 51, `bunching` 16, `service_summary` 2. This is a superset of the 76 records PR #87 reported. |
| S3 | Messages flow end to end (raw → enriched → insight_input → insights) | **PARTIAL**: flows on produce, does not stream | Hourly counts of enriched messages mirror every raw batch (Dec 12 21h 135/135, Dec 13 09h 42/42, 14h 96/96). The newest raw and enriched timestamps are both 14:34:23Z, and the newest insight is 14:35:36Z. Two watermark reads (14:39:52Z and 14:41:39Z) are identical: raw 311, enriched 319, alerts 2, insight_input 371, insights 125. That 14:34 batch came from the builder's own manual `--once` produce. The `*/30` ingest cron actually ran **twice in ~17 h** (Dec 12 21:16Z, Dec 13 09:12Z). Between produces the agent is RUNNING but idle. |
| S4 | Enrichment adds static GTFS stops (STEERING product definition) | **CONTRADICTED** | `stop_id` is null in **311/311** raw records; the records the DDOT poller publishes have no stop field at all. So the `LEFT JOIN detroit_transit_dim_gtfs_stops_typed ON v.stop_id = s.key` never matches. `stop_count = COUNT(DISTINCT stop_id)` is 0 in 120/120 route windows (2 alert rows are null). Route names do join (Avro bytes show "Grand River"). The `bunching` signal therefore cannot fire on current data, and stop-level enrichment is empty. |
| S5 | `bunching` outputs are correct after the `stop_count >= 1` fix | **CONTRADICTED for retained data** | All 16 `bunching` rows are from window `2026-12-12 21:16`, with `stop_count=0` and vehicle counts 3–7. These are the pre-fix misclassifications that PR #87 discloses. They sit on a compacted topic with `retention.ms=-1`, keyed by route and window, so no later window overwrites them. Any consumer of `detroit.transit.insights` (UI, Lightning, demo) sees 16 false bunching alerts. |
| S6 | Lightning Table on `detroit.transit.enriched.vehicle_positions` (PR #80) | **PROVEN** | RTCE REST describe (`GET /rtce/v1/rtce-topics`) in [run 49121236610](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49121236610) artifact `describe.json`: `status.phase: ACTIVE`, `topic_name` matches, created 14:18:03Z, env `env-n9y8kv`, cluster `lkc-81owqp7`. The first two attempts were red (CLI installer `unable to find ''`, then CLI `must log in … username and password`). The builder switched to the REST read-back. |
| S7 | PR #80 spend is gated by merge | **CONTRADICTED at 14:19Z; fixed going forward** (commits `4c35ba6`/`46826e4`: pull-request runs now only read; plan and apply run only on `workflow_dispatch`). The table created from the PR is still live and billing. | `lightning-table.yml` runs `terraform apply` on `pull_request`. The table was created live at 14:19:10Z ([run 49120509810](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49120509810)) on an unmerged branch. B3 CCU metering began before any merge decision and continues even if the PR is closed. A later PR #80 commit adds a B3 [BUDGET.md](BUDGET.md) ledger row (~$2 estimate), but that row lands only if the PR merges. A PR-branch run uploaded a `terraform-state` artifact (16678378468) that `main` workflows restore as "latest". The size grew 6277 → 6557 B, so nothing was dropped. |
| S8 | Enrich statement RUNNING (CYCLELOG #55→#66 / #67 rows) | **Phase claim stale; data claim holds** | Live phase of `detroit-transit-enrich-vehicle-positions` (`CREATE OR ALTER MATERIALIZED TABLE`, created 05:43:09Z) is **COMPLETED**. The #77 deploy ([run 49072973258](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49072973258)) failed its own `--want RUNNING` gate on that status. S3 shows enriched rows still track raw batches after 05:43Z, so the materialized-table pipeline runs even though the DDL statement reads COMPLETED. The flink-statements gate is a false negative for this statement shape, and "RUNNING" in CYCLELOG no longer describes live state. |
| S9 | Stream Lineage evidence (PR #87 `flink/agents/lineage.json`, CYCLELOG "captured") | **UNPROVEN as lineage** | `lineage.json` is a hand-assembled node/edge list. It is honestly labeled "Not a Confluent Console PNG export", and its edges match the statement SQL and the S1 phases. It is a useful map but not Stream Lineage output. Catalog lineage returned 404 to the builder. No screenshot exists in the repo, and [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) still lists it as missing (BACKLOG item 2, HUMAN). |
| S10 | PR #87 live evidence was gated before merge | **UNPROVEN at merge time** | `streaming-agent.yml` is `workflow_dispatch`-only and has **zero runs**. PR #87's checks were ensure-labels, reconcile, and verify-gate, none of which reads Flink statements or topic contents. The phases and consume counts in the PR body were builder self-report until this verifier's S1–S2 read-back confirmed them after merge. |
| S10b | PR #80 docs are consistent with `main` | **RESOLVED** (re-checked about 14:55Z: PR is `MERGEABLE`; checklist now reads "Streaming Agent and Lightning Table are both live"). Earlier state: | After #87 merged, PR #80's `SUBMISSION_CHECKLIST.md` text says "Streaming Agents are not in this entry", which is false on `main` (S1). A local `git merge` of PR #80 head into `origin/main` conflicts in `BACKLOG.md`, `BUDGET.md`, `CYCLELOG.md`, `SUBMISSION_CHECKLIST.md`, and `.cursor/skills/verify-confluent/features/README.md`. The live Lightning Table (S6) is unaffected. |
| S11 | Platform baseline (env, cluster, pool, topics) | **PROVEN** | Reconcile at 14:18Z ([run 49120509726](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49120509726)): `detroit-transit-mesh` / ESSENTIALS; `lkc-81owqp7` AWS us-east-1 SINGLE_ZONE; `lfcp-mvx85ox` PROVISIONED, `current_cfu=2` of 5. The four declared topics are present plus ops/dims/typed views. `detroit.transit.insight_input` and `detroit.transit.insights` exist (6 partitions each, S3). |

### Dispatcher ([DISPATCHER.md](DISPATCHER.md))

| # | Behavior | Verdict | Evidence |
| --- | --- | --- | --- |
| D1 | Merge trigger launches the next backlog item | **PROVEN** | [Run 49119629579](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49119629579) (merge of #78): `agent.dispatcher.launched`, `builder` / `build`, `starting_ref: main`, `agent_id bc-89a73eec-…`. That agent opened PR #80. This also proves `CURSOR_API_KEY` is set. |
| D2 | Next-item selection skips done work | **FAILS** | On the #87 merge, [run 49122598103](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49122598103) launched builder `bc-d46194f4-2565-4140-9695-4d1020aaa836` for `backlog-1-d-streaming-agent-shipped-detroit-transit-live-agent-amazon-`. That item now reads "Streaming Agent shipped … **Verify:** done for the agent". Two causes. First, `parse_backlog` only excludes the `## Done` section and `~~struck~~` lines, so an item marked done in place stays launchable. Second, item keys are `slug(title)`, so editing the text mints a new key that bypasses `already_in_flight` and `already_decided`. Reproduced: `dispatch.py --dry-run --trigger pr_merged --no-github --revert-rate 0 --backlog <main BACKLOG.md>` → `launched … backlog-1-d-streaming-agent-shipped-…`. Every future merge repeats this until item 1 moves to Done or is struck. |
| D3 | `workflow_run` on verify-gate: green → `skipped/gate_passed` | **PROVEN** | More than 10 live decisions since 14:09Z, all `skipped reason=gate_passed`. The red-gate fixer launch path is **not yet exercised live**. |
| D4 | 15-minute schedule catch-net | **UNPROVEN live** | Zero `schedule` runs of `dispatcher.yml` in the 35 minutes after merge (14:09Z → 14:44Z). That is consistent with the ingest cron's sparse firing (S3). Window logic is correct hermetically: `--now 2026-12-14T07:58Z` launches; `08:00:30Z` and `08:30Z` → `outside_build_window`, exit 0. |
| D5 | Revert-rate pause gate | **PROVEN (hermetic)** | `--revert-rate 0.2` → `skipped reason=revert_rate_budget`; `test_revert_pause_skips_launch` OK. |
| D6 | Two-failure rule escalates instead of relaunching | **PROVEN (unit)** | `test_two_failures_escalate_instead_of_fixer` and `test_second_failure_with_open_issue_does_not_relaunch` OK. Not observed live. |
| D7 | Envelope gate (builder blocked when the build envelope is exhausted, fixer allowed) | **PROVEN (unit)** | `test_build_envelope_blocks_builder_not_fixer` OK. |
| D8 | Idle-green nudge needs a fully green PR | **PROVEN (code + unit)** | `is_green` is false on any `FAILURE` check, which kept PR #80 out of the nudge while `lightning-table` was red. `test_green_check_requires_verify_gate` OK. |
| D9 | Fail-soft without the secret | **PROVEN (hermetic)** | `env -u CURSOR_API_KEY … --trigger pr_merged` prints exactly `CURSOR_API_KEY secret is not set; dispatcher skipped launch (fail-soft).`, exits 0, and records `skipped reason=missing_cursor_api_key`. Not observable live because the secret is set (D1). |
| D10 | Non-2xx / network error fails soft | **PROVEN (stub probe)** | `execute()` with an opener raising HTTP 500 or `URLError` → `Cursor API call failed; dispatcher skipped launch (fail-soft).` and `skipped reason=api_error`. `main()` returns 0. No unit test covers this path. |
| D11 | Decisions follow the PR #76 envelope contract | **PROVEN** | Every live decision artifact carries `event_id`, `type`, `family=agent`, `topic=detroit.transit.ops.events`, and all payload fields DISPATCHER.md lists. Idempotency keys are deterministic. No secrets. `python3 -m unittest tools/dispatcher/test_dispatch.py`: 19 tests OK. |

Dispatcher nits (no verdict change): stdout `api_status=200` is a literal, not the measured status. `dispatch_trigger` reads `gate_failed` on green gate runs (it names the path, not the outcome). A red non-verify-gate check, such as `lightning-table`, never wakes a gate-fixer.

### Rubric: Kent Beck's test desiderata (per Blake, from Ben O'Mahony's "Hardening Codebases for Agentic Engineering")

**What I judged.**

- **The verify gate.** `tools/verify/run_all.sh`, the only thing `verify-gate.yml` runs. It has four checks: ODPS/ODCS, Terraform, DDOT feeds, and Credential inventory.
- **The fleet tests.** 11 test files with 67 tests total:
  - `.github/scripts/tests`: 12
  - `tools/dispatcher`: 19
  - `tools/reverts`: 4
  - `tools/telemetry`: 4
  - `ingest/ddot_gtfsrt`: 18
  - `ingest/open311`: 10

**How I measured it.**

- Each suite ran twice.
- Each suite and gate check also ran under `unshare -rn`, which cuts off the network.
- I counted verify-gate conclusions over the last 81 runs and compared them with the deploys that ran on `main` after each merge.

| Property | Verify gate | Fleet tests | Evidence |
| --- | --- | --- | --- |
| Isolated | **LACKS** | has | With no network, **all three** executable gate checks fail. ODPS/ODCS fetches the Bitol schemas from `raw.githubusercontent.com` at run time (`URLError … name resolution`); the URLs are SHA-pinned, but nothing is vendored. Terraform `init` needs `registry.terraform.io`. DDOT feeds needs `myddotbus.com`. All 67 fleet tests pass offline. |
| Composable | has | has | Each check is its own script, and `run_all.sh` only sequences them. Suites run independently. |
| Deterministic | **LACKS** | has | DDOT feeds asserts a third-party server's live state (HTTP 2xx, protobuf content type, non-empty body), so the same commit can flip on an outage unrelated to the change. Fleet suites gave identical results on both runs and offline. |
| Fast | has | has | The gate takes about 14–25 s in CI. Every fleet suite finishes in ≤ 0.25 s. |
| Writable | has | has | Adding a check means a script plus one entry in each of `run_all.sh`'s two arrays. The tests are plain unittest/pytest. |
| Readable | has | has | One `- Check: PASS/FAIL/SKIP` line per check. Test names state their intent. |
| Behavioral | **LACKS** | mostly has | No gate check exercises behavior a PR changes. Terraform runs `validate` only (no plan). ODPS/ODCS checks manifest shape. DDOT tests the outside world. The gate runs **none** of the 67 unit tests, and nothing checks Flink SQL, workflows, the dispatcher, pollers, or Streaming Agent statements. |
| Structure-insensitive | has | **partly lacks** | `test_real_backlog_skips_human_and_done` and `test_cli_dry_run_against_repo` read the live `BACKLOG.md` and assert that the top item mentions "Streaming Agent". I struck through the shipped item 1 in a scratch worktree, which is the correct fix for D2. Both tests then **fail**: they assert on the backlog's wording, not on dispatcher behavior, and pass today only *because of* D2. `test_workflow_yaml_declares_triggers` greps YAML for literal strings. |
| Automated | partly | **LACKS** | The gate runs on every PR and push, but Credential inventory reports **SKIP in 8/8** recent CI runs, so in practice the gate is three checks. No workflow runs any fleet test file: grepping `.github/workflows/` for `unittest`, `pytest` or `test_*.py` finds nothing. The ingest suites also need dependencies that no gate job installs. |
| Specific | partly | has | A gate failure names the check. A DDOT failure points at an external outage rather than the change, and a green result says nothing about which product area is sound. |
| Predictive | **LACKS** | **partly lacks** | verify-gate: **81 success / 0 failure**. Meanwhile, **12 of the 13** `flink-statements` deploys on `main` (#55→#65 and #77) failed right after green-gated merges. Gate-green merges also include the D2 dispatcher defect and PR #87, which had zero Streaming Agent read-back. The dispatcher tests passed 19/19 while D2 shipped. |
| Inspiring | **LACKS** | partly | The fleet doesn't treat green as proof. STEERING says "green CI alone" is a proxy. Every product PR ran its own side-check for real proof (`lightning-table`, `reconcile-confluent`, builder-local deploys). |

**Verdict.** The verify gate lacks **isolated, deterministic, behavioral, predictive, and inspiring**, and is only **partly automated and specific**. It is fast, readable and composable, but it checks shapes and the outside world, not this repo's behavior. The fleet tests have the isolated/deterministic/fast core, but are **not automated** (never run in CI). The dispatcher suite is **partly structure-sensitive and non-predictive**: two tests are tied to the backlog's wording and encode D2.

### Rubric: one-correction standard

Rule applied: acceptance criteria should let an agent converge with at most **one** correction cycle. More than one correction is a **specification defect**, not an agent defect. Corrections are counted from fix commits and fix PRs aimed at the item's own acceptance check; rebases and bookkeeping don't count.

| Item / PR | Corrections | Verdict | What the spec left out (evidence) |
| --- | ---: | --- | --- |
| BACKLOG #5 / cycle C4, Flink enrichment (#53 → #55 → #56–#66) | **11** | **SPEC DEFECT** | The acceptance criterion was "enrich RUNNING", with no Confluent Flink dialect contract and no pre-merge executable check. Each of #56–#65 fixed one dialect or API rejection discovered post-merge: env collision, `json-registry`, key column, `DISTRIBUTED BY`, `OR REPLACE`, `PROCTIME`, `IF NOT EXISTS`, typed views, BYTES key, `CURRENT_TIMESTAMP`. That's 12 red `main` deploys. The criterion itself is also wrong for this statement shape: a `CREATE OR ALTER MATERIALIZED TABLE` reports COMPLETED while still flowing (S8). The #77 deploy therefore failed again on a criterion, not a fault. |
| Confluent live read-back recipe (PR #71, then PR #80) | **3 + 3** | **SPEC DEFECT (recurring)** | Both agents went CLI install fix → CLI auth/login failure → switch to Cloud REST. #71: `1e3cc27`, `0ada705`, `837288c`. #80: `42acc53`, `de812e1`, then the REST read-back. [VERIFICATION.md](VERIFICATION.md) §2 and `verify-confluent/SKILL.md` still prescribe `confluent …` CLI reads. With service API keys those fail: `confluent rtce` demands a user login, and `cnfl.io/cli` without a version fails. The same failure in two independent agents rules out agent error. |
| BACKLOG #7 / C1, Terraform standup (`terraform.yml` runs 48916978291 → 48924942512) | **4** | **SPEC DEFECT** | No code changed between runs. The fixes were prerequisites the criteria never listed: Cloud vs cluster API key (2 runs of `401 … not a Cluster API Key`; CLAUDE.md mentions it, but the backlog item didn't make it a precondition), payment method on file (`402 … No credit card on file`, which contradicts BUDGET.md's credit-only assumption), and API-key propagation delay (`error waiting for Kafka API Key … to sync`). |
| PR #80, Lightning Table | **4** | **SPEC DEFECT** | Two corrections came from the read-back recipe above. Two came from apply-on-PR (`4c35ba6`, `46826e4`, after this verifier's S7 comment). STEERING lets a plan-first apply proceed without human approval, and no spec says where applies may run, so apply-on-`pull_request` was spec-permitted. |
| PR #83, maturity evidence read-back (open) | **2** (provisional) | **SPEC DEFECT** | `a55b720` (per-partition watermark errors) and `c9f5bac` (binary payload decode). Topic wire formats are not stated in any contract the agent reads: enriched is registry Avro, raw is JSON. This verifier hit the same wall decoding enriched as JSON. |
| BACKLOG #1 (D), "Streaming Agent **and/or** Lightning Tables … Prefer one" | 2 builds + 1 relaunch | **SPEC DEFECT** | The "and/or" wording let two independent completions happen (#80 Lightning, #87 agent). The item also has no machine-readable done state, so the dispatcher relaunched it after #87 (`bc-d46194f4-…`, D2). |
| PR #87, Streaming Agent | 1 visible (`stop_count >= 1` bunching guard) | within standard | It also depends on data that doesn't exist: `stop_id` is absent upstream (S4). Pre-PR iterations aren't visible; the leftover FAILED `detroit-transit-tumble-probe` statement shows at least one live retry. |
| PR #84 Open311 (1 fix), #78 dispatcher, #76/#77 (rebase only) | ≤ 1 | within standard | — |

**Verdict.** Six specification defects. The recurring pattern is acceptance criteria that name an outcome ("RUNNING", "read-back", "applied") without the executable check, credential type, or platform constraint that would let an agent hit it on the first try.

### What would flip the red rows

- **S3:** an ingest producer that actually runs on cadence, shown by two watermark reads ≥ 30 min apart where raw, enriched, and insights all advance with no manual produce in between.
- **S4:** either raw records that carry `stop_id` (from the vehicle position, if DDOT sets it, or from the trips feed's `stop_time_update`), or dropping "stops" from the product claim and the `bunching` signal.
- **S5:** tombstones or overwrites for the 16 `2026-12-12 21:16` bunching keys, shown by a consume with zero `bunching` rows where `stop_count=0`.
- **S7:** a ledger row for B3. Further live applies should move behind merge (or `workflow_dispatch` on `main`).
- **S9:** a hosted Console Stream Lineage image (HUMAN, BACKLOG 2).
- **D2:** BACKLOG item 1 moved to Done or struck through. The dispatcher should key items by something stable, not slugged prose.
- **D4:** one observed `schedule` run with its decision artifact.
- **Beck / gate:** the gate runs the 67 fleet tests. The Bitol schemas and the Terraform provider are vendored or cached, so the gate passes offline. DDOT liveness moves to a separate, non-blocking freshness signal. At least one behavioral check covers a Flink statement shape and a dispatcher BACKLOG fixture rather than the live BACKLOG.
- **One-correction:** each flagged item states its executable check, its credential type (Cloud REST with a service key, not the CLI), and its platform constraints before the next agent picks it up.

### Gate for this PR

ODPS/ODCS PASS · Terraform PASS (`terraform validate`, v1.9.8) · DDOT feeds PASS · Credential inventory SKIP (no live inputs on the verifier VM).

Lifecycle events: `agent.cycle.started` (`verifier-streamhouse-2026-12-13-started`) and `agent.cycle.completed` (`verifier-streamhouse-2026-12-13-completed`), emitted with `tools/ops_events/emit.py` to the file sink (`kafka=skipped-no-kafka-creds`).
