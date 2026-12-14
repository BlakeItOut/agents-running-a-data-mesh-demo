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

## Pre-submission verification sweep — Mon Dec 14 2026, 01:43–01:50 UTC (5:43 PM PT Sun)

Verifier role, `cost_class: operating`. Evidence and verdicts only: no builder code was changed and nothing was merged. Target: `main` at `9e2cfe7`, after the 19:07Z drain, the six automated reverts (#100–#105), and the 21:3xZ re-landings. Live identities: env `env-n9y8kv`, cluster `lkc-81owqp7`, Flink pool `lfcp-mvx85ox`, Schema Registry `lsrc-yoxm98j`. Deadline: 07:59 UTC (11:59 PM PT).

**Method.** All calls were read-only, using the newest `terraform-state` artifact (16697698816, `main`, 21:37:53Z):

- Flink Statements API `GET`
- Kafka watermarks plus a full consume (throwaway group, no commits)
- Schema Registry `GET /subjects`, plus versions and Avro decode of enriched and insights rows
- Stream Catalog `GET /catalog/v1/entity/type/kafka_topic/name/…` with the Schema Registry key

Credential files were deleted after use.

The RTCE (Lightning) API needs the Cloud API key. All three keys in state return 401 on it, so Lightning rests on the latest Actions read-back.

### Per-claim verdicts

| # | Submission claim | Verdict | Live evidence (UTC) |
| --- | --- | --- | --- |
| P1 | Streaming Agent exists and runs | **PROVEN** | 01:43:41Z: `detroit-transit-create-live-agent` (CREATE_AGENT) COMPLETED. `detroit-transit-insight-input-copy`, `detroit-transit-live-insights`, `detroit-transit-live-alert-insights` all **RUNNING**. Pool total: 23 statements (3 RUNNING, 19 COMPLETED, 1 FAILED leftover `detroit-transit-tumble-probe`). |
| P2 | Streaming Agent output is real | **PROVEN** | 162 decoded records on `detroit.transit.insights`, **162/162** `agent_status=SUCCESS`, with model JSON in `response`. |
| P3 | Streaming Agent output is current | **PARTIAL** | Newest insight was written at 01:18:50Z for window `2026-12-14 01:11`, about 25 min old at read time. The ingest cron actually ran **3 times in ~28 h** (Dec 12 21:16Z, Dec 13 09:12Z, Dec 14 01:12Z). Tumbling windows close only when the next batch advances the watermark. At 01:13Z the agent emitted windows from **`2026-12-13 15:43`**, roughly 9.5 h late. With no manual produce, the newest insight at judging time will be as old as the last poll, possibly hours. |
| P4 | Insight content is correct | **CONTRADICTED (16 rows)** | All **16** `bunching` rows are still the pre-fix `2026-12-12 21:16` window with `stop_count=0`. They sit on a compacted topic with `retention.ms=-1`. Recent output is clean: the last 40 rows are `headway_gap` 31 and `steady` 9. |
| P5 | Lightning Table live on the enriched stream | **PROVEN at 21:32:12Z; not re-readable now** | RTCE describe (`lightning-table` [run 49166619346](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49166619346)): `status.phase: ACTIVE`, topic `detroit.transit.enriched.vehicle_positions`. `confluent_rtce_topic.enriched_vehicle_positions` is in state serial 150. The `lightning_table_topic` output is missing from state outputs (stale outputs, not a missing resource). Fresh proof needs one `workflow_dispatch` of `lightning-table` with the Cloud key before filing. |
| P6 | Schemas registered for every topic | **PARTIAL** | Schema Registry has 9 subjects, one for each Terraform topic (all version 1; global compatibility BACKWARD). **`detroit.transit.dim.gtfs_route_stop_cell` (506,346 messages) has no subject.** It isn't in Terraform: PR #99 created it with the Kafka admin API, and it now **feeds the live enrichment**. `detroit.civic.open311.requests` is declared in `terraform/topics.tf` (#84) but **does not exist live**. The six `*_typed` / `*_keyed` names are Flink view entries with no partitions (UNKNOWN_TOPIC_OR_PART) and are excluded. |
| P7 | Enriched schema in the submission | **PROVEN** | Live subject `detroit.transit.enriched.vehicle_positions-value` latest: version 1, id 100001, AVRO. It is JSON-equal to `submission/evidence/enriched-vehicle-positions-value.avsc`. |
| P8 | Flink enrichment running | **PROVEN in data; statement phase COMPLETED** | `detroit-transit-enrich-vehicle-positions` (CREATE_OR_ALTER_MATERIALIZED_TABLE) is COMPLETED, created **15:32:26Z**. Enriched rows track raw batches: raw and enriched newest are both 01:13:10Z; retained raw 479, enriched 543. |
| P9 | Submission "Flink query" field matches what runs | **CONTRADICTED on `main`** | Live `spec.statement` is 1999 bytes, SHA-256 `1f2d5d336ef6…`. `SUBMISSION.md` on `main` pastes the 1451-byte `12519e22…` query, which equals `flink/sql/03_enrich_vehicle_positions.sql` on `main`. The live statement is **byte-identical to PR #99's** branch file. #99 is unmerged and CONFLICTING, and it replaced the production statement at 15:32Z (route + position cell join). Open PR #107 already pastes the live text. Either way, the pasted query and `main`'s `flink/sql/` disagree unless #99's SQL lands. `check_submission_paste.sh` passes on `main` because it compares the paste with the repo file, not live state. |
| P10 | Stops are resolved (STEERING product definition) | **PROVEN live, not on `main`** | Enriched rows with `stop_id`/`stop_name` set, by hour: Dec 13 14h **0/96** → 15h 51/130 → Dec 14 01h **77/94**. This comes only from #99's statement. Insights `stop_count`: 144 rows are 0, 16 rows are ≥ 1. |
| P11 | Stream lineage | **NOT PROVEN; catalog shows zero edges** | With the Schema Registry key that #99 said was missing (now in state via #92), `GET {sr}/catalog/v1/entity/type/kafka_topic/name/lkc-81owqp7:{topic}` returns **200** for raw, enriched and insights, with governance tags present (e.g. `MeshProduct`, `StreamingAgent`). But `inputToProcesses`, `outputFromProcesses`, `input_for_pipelines`, `output_for_pipelines`, `connectors` are **all 0**. The form link (`submission/lineage-export.json`) is a declared export, not Confluent lineage. No console image exists: `main/docs/evidence/lineage/stream-lineage.png` returns 404. |
| P12 | Lineage form link resolves | **FRAGILE on `main`** | `SUBMISSION.md` on `main` gives `raw.githubusercontent.com/…/cursor/submission-final-assembly-form-ready-887a/submission/lineage-export.json`. That is #107's head branch, and the repo has `delete_branch_on_merge: true`, so the link 404s once #107 merges. #107 switches it to `main/submission/lineage-export.json` (200 now). |
| P13 | App screenshot | **NOT ON `main`** | `main/docs/evidence/ui/app-screenshot-desktop.png` returns **404**. The image exists only on #106 (CONFLICTING) and #107. #107's form link points at that `main` path. |
| P14 | Business-problem paragraph | **HUMAN, staged** | `main` still reads `OWNER TO WRITE`. #107 carries the paragraph that Blake approved (per its body; 405 chars, sha `c1f00712…`). I did not judge authorship; this is a human gate. Job title, company and email are UNVERIFIED (human fields). |
| P15 | Public repo | **PROVEN** | `gh repo view` → `PUBLIC`. |
| P16 | Transit Live maturity | **M2 is honest; M3 is not earned** | The manifest claims M2 and `check_odps_odcs.sh` passes it (`PASS maturity evidence … claims M2`). The ODCS carries column `quality` rules. M3 criteria: data flowing ✅ (in batches); DQ rules ✅; feed liveness ❌ (3 polls/28 h; the 19,253–56,166 s gaps are from #99's own measurements); lineage visible ❌ (P11, zero catalog edges). **Contradiction on `main`:** `MATURITY_EVIDENCE.md` (#83, written before #90) still says "**Detroit Transit Live is M0** … no ODPS manifest". The manifest comments still say "MATURITY.md on PR #40 (not on main)", although #40 has landed. |
| P17 | The #99 gaps as they actually stand | Stop resolution: **done live, not landed**. Lineage: **open** (catalog read now possible, returns 0 edges). SLA: **not landed** | #99 is OPEN, CONFLICTING, reconcile FAILURE, and its body says "Do not merge". The cell topic is outside Terraform and has no schema (P6). The SLA (`latency 120 s`, `freshness 86400 s`) exists only on the #99 branch. The observed max gap of 56,166 s sits inside that freshness bound. |
| P18 | Declared ↔ actual reconciliation | **BROKEN since ~21:11Z** | `reconcile-confluent` failed on 11 of the last 12 runs (`401 Unauthorized` reading `lsrc-yoxm98j/…-value/latest` and tags during Terraform refresh). #90, #92, #84 and #81 merged with red reconcile, so the check isn't required. Live drift it cannot see: P9/P10 (statement from unmerged #99), P6 (cell topic, missing Open311 topic). |

### Things that would embarrass the submission tonight

1. **Flink query paste ≠ repo SQL (P9).** `main`'s paste is not what runs. #107's paste is what runs, but that SQL exists only on unmerged, conflicting #99. A judge who opens `flink/sql/03_enrich_vehicle_positions.sql` sees a different query from the form.
2. **Dead links if copied from the wrong place (P12, P13).** `main`'s lineage link dies when #107 merges (branch auto-delete). #107's screenshot link is 404 until #106 or #107 lands on `main`.
3. **False alerts in the agent product (P4).** 16 permanent `bunching` alerts with `stop_count=0` in `detroit.transit.insights`.
4. **"Current" output that isn't (P3).** Ingest runs about every 12 h. Without a produce shortly before filing, the newest insight and enriched row will be hours old, and the agent emits windows about 9.5 h late.
5. **"Schemas for every topic" overclaims (P6).** The 506k-message cell topic has no subject, and the declared Open311 topic doesn't exist.
6. **Self-contradicting maturity docs (P16).** `MATURITY_EVIDENCE.md` says M0 / no manifest while the manifest says M2.
7. **Lightning proof is about 4 h old (P5).** It needs one Cloud-key read-back before filing.

Not embarrassing, but worth closing: stale revert PRs #100 and #105 (both CONFLICTING, no auto-merge) still target commits on green `main`. `ops-events-billing.yml` and `ops-events-dataquality.yml` fail at 0 s with no log on every push to `main`.

### Rubric re-run on the current gate (Beck desiderata)

`run_all.sh` now runs 8 checks: ODPS/ODCS, Container, Assertion density, Contract lint, Terraform, DDOT feeds, Credential inventory, and Submission paste. `verify-gate.yml` also runs `unittest discover -s tools/data_quality` (19 tests in CI). Local result: all PASS (Credential inventory SKIP) in **6 s**. Offline (`unshare -rn`): Container, Assertion density, Contract lint, Submission paste and data_quality pass. **ODPS/ODCS, Terraform and DDOT feeds fail.**

| Property | Then (pass 2) | Now | Evidence |
| --- | --- | --- | --- |
| Isolated | lacks | **lacks** | The same three network-bound checks fail offline. The five new checks are isolated. |
| Deterministic | lacks | **lacks — now observed** | #107's gate failed at 01:44:58Z on `DDOT feeds: FAIL … HTTP 000` for all three feeds ([run 49193741921](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49193741921)). Commit `5b273a1` "Retrigger verify-gate after a DDOT connection failure" then went green with no code change. |
| Behavioral | lacks | **partly** | New: data-quality CEL rules (19 tests) and contract lint exercise real rules. Still not in the gate: dispatcher (25), ingest (28), ops-events/cycle (12), reverts (4), telemetry (4). No check exercises a Flink statement against live or a fixture. |
| Predictive | lacks | **partly** | The gate now fails: 16 failures since 15:00Z, versus 0 of 81 before. It caught the drain's six red `main` pushes (ODPS/ODCS FAIL) and opened reverts. It still passed `main` while the live Flink statement, the paste, and the declared topics drifted (P6, P9, P18). `check_submission_paste.sh` compares declared to declared, so it is green against a stale live paste. |
| Structure-insensitive | partly lacks | **partly lacks** | Observed cost: #95 commit `7fba6fc` "Match the dispatcher backlog test to the current open item", the backlog-wording coupling flagged in pass 2. The new assertion-density sensor counts `assert` statements against a SHA-pinned baseline, so it measures code shape by design: a behavior-preserving refactor can trip it. |
| Automated | partly | **partly** | Credential inventory is still SKIP in CI. 73 fleet tests still run in no workflow. `reconcile-confluent` runs but is red and not required (P18). |
| Specific | partly | **partly** | A DDOT failure points at a third-party outage, not the change. |
| Fast / readable / writable / composable | has | **has** | 6 s locally. One line per check. Adding a check means one script plus two array entries. |
| Inspiring | lacks | **lacks** | Merges proceed past red reconcile. The submission PR reran the gate to get past an outage. |

**Verdict on the gate now:** it still lacks **isolated** and **deterministic**, and both now have a recorded cost. It is only partly behavioral, predictive, structure-insensitive, automated and specific. It improved: five new isolated checks, a CEL suite, and the ability to fail.

### One-correction standard applied to the gate itself

| Loop | Corrections | Verdict | Spec gap |
| --- | ---: | --- | --- |
| Gate on the 19:07Z drain (9 merges in ~60 s) | 6 red `main` pushes → 6 automated reverts → all closed → re-land series #80–#98 | **SPEC DEFECT** | Each PR was green against its own base. Merged back-to-back, `main` failed ODPS/ODCS on intermediate states (runs 49151187508, 49151248805: `1`/`2 ODPS/ODCS check(s) failed`). No merge queue and no "up to date with `main`" requirement, so the spec permits merging stale-base green PRs. |
| #107 submission package against the gate | 2 (DDOT retrigger `5b273a1`; Flink paste refresh `0abec11`) | **SPEC DEFECT** | The gate blocks on a third-party feed. Paste correctness is defined against the repo file, not the live statement, so the agent had to correct against live by hand. |
| #95 merge autonomy | 2 (`7fba6fc` backlog-wording test, `750012a` duplicate contract id) | **SPEC DEFECT** | Tests and contract ids keyed to mutable prose and duplicated ids, with no uniqueness rule stated up front. |
| #99 Transit Live gaps | 2 merges of `main` plus 4 iterations, still CONFLICTING | **SPEC DEFECT (open)** | Its acceptance needs a credential the spec said didn't exist (it now does) and a live statement replacement that no spec forbids before merge. |
| #94 gate sensors, #88 dispatcher fix, #90, #92 | ≤ 1 | within standard | — |

### Gate for this PR

ODPS/ODCS PASS · Container PASS · Assertion density PASS · Contract lint PASS · Terraform PASS (`terraform validate`, v1.9.8) · DDOT feeds PASS · Credential inventory SKIP (no live inputs) · Submission paste PASS · `tools/data_quality` unittest OK.

Lifecycle events: `agent.cycle.started` (`verifier-presubmission-2026-12-14-started`) and `agent.cycle.completed` (`verifier-presubmission-2026-12-14-completed`), emitted with `tools/ops_events/emit.py` to the file sink.
