# GARDENING_SWEEP_2 — stale-PR consolidation

| Field | Value |
| --- | --- |
| **When (UTC)** | 2026-12-13T14:20Z |
| **Trigger** | `manual.gardening.sweep` — scoped to stale PRs #31, #41, #43, #46, #49, #51 |
| **main SHA** | `3210cc2` (`Merge pull request #78 … event-driven dispatcher`) |
| **Deadline** | Sun Dec 13, 2026 11:59 PM PST (`2026-12-14T07:59:59Z`, ~17.7h at sweep time) |
| **Gardener posture** | Report / groom / flag only. No PR closed or merged by this sweep — Atlas decides from the evidence below. |
| **Role / cost_class** | `gardener` / `operating` ([STEERING.md](STEERING.md) role map) |
| **Cycles run** | 1 Stale-PR · 2 CYCLELOG consolidation · 7 Dead-surface (flag). Cycles 3–6 out of scope for this pass. |

---

## 1. Stale-PR sweep

Idle threshold: **>30 minutes** ([GARDENING.md](GARDENING.md) compressed doctrine). All six are idle by days and `mergeable=CONFLICTING` / `mergeStateStatus=DIRTY` against `main` (`gh pr view <n> --json mergeable,mergeStateStatus`).

| PR | Idle (min) | Head | Decision | Superseded by |
| ---: | ---: | --- | --- | --- |
| [#31](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/31) | 170,487 | `366ccd6` | **(b) ready to close** | [STEERING.md](STEERING.md) / [PLAN.md](PLAN.md) Detroit-transit track (#35 onward); `terraform/` rewritten for Detroit (#33); PR #30 it cites as proof is now **CLOSED** |
| [#41](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/41) | 2,229 | `d7e9f6a` | **(b) ready to close** | #35 merge recorded in [BACKLOG.md](BACKLOG.md) Done #1 + CYCLELOG roll-up (this PR) |
| [#43](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/43) | 2,221 | `ba07067` | **(b) ready to close** | [BACKLOG.md](BACKLOG.md) Done #1–#2 (#42 done) + CYCLELOG roll-up (this PR) |
| [#46](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/46) | 2,198 | `aa689a6` | **(b) ready to close** | Merged [#76](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/76) (`30dfb74` on `main`, merged 2026-12-13T05:42:37Z) — explicitly "extends #46" |
| [#49](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/49) | 2,182 | `eeb2c87` | **(b) ready to close** | [BACKLOG.md](BACKLOG.md) Done #5 (Terraform live `env-n9y8kv`) + CYCLELOG roll-up (this PR) |
| [#51](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/51) | 2,173 | `6a37060` | **(b) ready to close** | [BACKLOG.md](BACKLOG.md) Done #1, #3, #4 (#50, #44 done) + CYCLELOG roll-up (this PR) |

No PR met option (a) "content still needed → rebase + verify-gate". Rebasing any of them would either re-add rows in a retired CYCLELOG column format, overwrite the restructured BACKLOG, or (for #46) revert #76.

### Per-PR evidence

**#31 — Align project status with the implemented agent pipeline** (2026-08-17, 87 commits behind `main`, 1 ahead).
- Docs half (`README.md`, `CLAUDE.md`, `docs/project/VISION_AND_STATUS.md`, `docs/agents/GETTING_STARTED.md`, `docs/workflows/EVALUATION_PHASE.md`) describes the 37-datagen / human-approval pipeline as the *current* product. That contradicts [STEERING.md](STEERING.md) (Detroit Transit Live → Opportunity Scan). Merging would deepen the drift BACKLOG #10 is trying to remove.
- Code half, checked against today's `terraform/outputs.tf`:
  - `scripts/setup-agents-env.sh`: #31's switch to `cluster_admin_api_key` / `cluster_admin_api_secret` / `kafka_cluster_id` is **still correct** — `main` still reads non-existent `kafka_api_key` / `kafka_api_secret` / `cluster_id` (lines 44–45, 49). But `schema_registry_*` outputs it also reads do not exist on `main` either, so #31's fix is incomplete.
  - `agents/implementation/implementation.py`: #31 renames `datagen_env` → `data_mesh_env`; the live scaffold resource is `confluent_environment.detroit_transit` (`terraform/main.tf:18`). #31's value is **wrong** for today's tree.
  - `agents/monitoring/deployment.py`: env-var IDs instead of hardcoded `lkc-nd1ng3` / `env-7zpqx1` — still valid, but the legacy `agents/` pipeline is not on the Streamhouse critical path.
- Residual captured as BACKLOG #34 (lane G, post-submit) instead of a rebase.

**#41 — Log steering-core cycle after PR #35 merge.** One CYCLELOG row in the retired 4-column format. #35 merged 2026-12-12T01:09:55Z (`53e1be2`). The row never landed on `main`; its content is now in the CYCLELOG consolidated roll-up (this PR) and BACKLOG Done #1.

**#43 — Post-merge bookkeeping for DDOT poller (#42).** BACKLOG strike-throughs for items 1–2 are on `main` in richer form (Done #1, #2 with mode + gate). CYCLELOG row → roll-up (this PR). #42 merged 2026-12-12T01:18:53Z (`2220e0d`).

**#46 — Replace cycle polling with build-events layer.** All 12 files exist on `main` in evolved form (`git diff aa689a6 origin/main -- <file>` shortstat per file):

| #46 file | On `main` |
| --- | --- |
| `.github/scripts/cycle_events.py` | Compatibility shim re-exporting every #46 helper (`make_event`, `parse_gate_results`, `extract_next_backlog_item`, `cyclelog_has_pr`, `build_cyclelog_row`, `append_cyclelog_entry`, `event_json_line`, `escalation_issue_*`, …) from `ops_events.py` — no function lost |
| `.github/scripts/tests/test_cycle_events.py` | Present; extended by `test_ops_events.py` |
| `cycle-dispatch-stub.yml`, `cycle-events-gate.yml`, `cycle-events-pr.yml` | Present, extended (+29/+83/+82 lines) with `GARDENER_DISPATCH_ENABLED`, revert wakes, `agent.*` emits |
| `data-products/build-events/*` (ODPS, ODCS, README, `.avsc`, `.schema.json`) | Present at v0.2.0; topic moved `detroit.mesh.build.events` → `detroit.transit.ops.events` (declared in `terraform/topics.tf`) |
| `events/DESIGN.md`, `.gitignore` | Present, extended |

Event vocabulary moved from bare names (`pr.merged`, `cycle.completed`, …) to the namespaced #76 enum (`github.pr.merged`, `agent.cycle.completed`, …). Rebasing #46 would regress the contract. #46's own Done row is BACKLOG Done #10.

**#49 — CYCLELOG: Terraform standup pipeline (#48).** One row; #48 merged 2026-12-12T01:56:22Z (`387de83`). Superseded by BACKLOG Done #5 (live env) and the roll-up (this PR).

**#51 — Post-merge bookkeeping for portal dims (#50).** BACKLOG intent (#42, #44, #50 done; #45 open; apply pending) is on `main` and further advanced (apply is live). Its CYCLELOG row also records a builder self-merge incident on #50 — preserved verbatim in the roll-up so the note is not lost. #50 merged 2026-12-12T02:06:10Z (`54e65bd`).

### Status comments posted

One comment per PR stating what superseded it and that it is ready to close (URLs in [§ Comment URLs](#comment-urls)). No close, no merge, no label change.

### Other open PRs (not in this sweep's scope)

[#34](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/34), [#40](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/40), [#45](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/45) remain idle and tracked as BACKLOG #5, #9, #3. [#80](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/80) is fresh (Lightning Table, BACKLOG #1). No comments posted on these.

---

## 2. CYCLELOG consolidation

The only content in #41/#43/#49/#51 not already on `main` is their CYCLELOG rows. Instead of rebasing four conflicting one-liners, one roll-up row is added **above** the history table in [CYCLELOG.md](CYCLELOG.md) covering #35, #42, #44 (never had a bookkeeping PR), #48, #50. Gate results are copied from the bookkeeping PRs / #44 body; no token numbers invented.

**Verify:** `## Log` table row count unchanged (11 rows before and after).

---

## 7. Dead-surface (flag for Blake — no deletes)

| Branch | Head | Note |
| --- | --- | --- |
| `cursor/align-status-docs-with-code-906d` | `366ccd6` | #31 head — spent once #31 closes |
| `cursor/cyclelog-steering-core-26db` | `d7e9f6a` | #41 head |
| `cursor/ddot-poller-cyclelog-9b5d` | `ba07067` | #43 head |
| `cursor/build-events-cycle-layer-15ec` | `aa689a6` | #46 head |
| `cursor/cyclelog-terraform-pipeline-5c88` | `eeb2c87` | #49 head |
| `cursor/cyclelog-portal-dims-8d4d` | `6a37060` | #51 head |
| `feat/data-product-real-time-gaming-intelligence-platform`, `…-20251029-185246` | — | #30 now **CLOSED**; both branches still on remote (flagged in sweep 1) |
| `feat/discovery-agent`, `fix/implementation-agent-pr-creation` | — | Still on remote, no PR (flagged in sweep 1) |

---

## Backlog deltas

- **#11 (H)** — updated: #30 already closed; remaining close-out set is #31, #41, #43, **#46**, #49, #51, each now carrying a gardener comment.
- **#34 (G, new, post-submit)** — fix `scripts/setup-agents-env.sh` Terraform output names against `terraform/outputs.tf` (salvaged from #31, corrected).

---

## Gate notes for this gardening PR

Docs-only change (`GARDENING_SWEEP_2.md`, `CYCLELOG.md`, `BACKLOG.md`, `GARDENING.md`). `tools/verify/run_all.sh`: ODPS/ODCS PASS · Terraform PASS (`terraform validate`, v1.9.8) · DDOT feeds PASS · Credential inventory SKIP (no live inputs). `.github/scripts/tests`: 12 passed.

---

## Emit log

`agent.*` events were emitted with `tools/ops_events/emit.py` (envelope validated by `ops_events.make_event`; `kafka=skipped-no-kafka-creds`, file sink `artifacts/ops-events/ops-events.jsonl`, gitignored). `gardening.*` names are not yet in the backbone enum, so per [GARDENING.md](GARDENING.md) they are recorded here only.

| Event | Key attributes |
| --- | --- |
| `agent.cycle.started` | `event_id=agent-cycle-started-gardening-sweep-2`, `occurred_at=2026-12-13T14:19:50.761Z`, `role=gardener`, `cost_class=operating`, `trigger=manual.gardening.sweep`, `targets=[31,41,43,46,49,51]`, `main_sha=3210cc2` |
| `gardening.findings.stale_pr` ×6 | `{31: 170487m, 41: 2229m, 43: 2221m, 46: 2198m, 49: 2182m, 51: 2173m}`, `recommendation=close` for all |
| `gardening.flag.pr_close` ×6 | `pr ∈ {31,41,43,46,49,51}`, `superseded_by` per §1 table |
| `gardening.findings.cyclelog_rollup` | `rows_added_to_summary=1`, `history_rows_before=11`, `history_rows_after=11`, `covers=[35,42,44,48,50]` |
| `gardening.backlog.added` | `item=34`, `lane=G`, `source_pr=31` |
| `gardening.flag.dead_branch` ×10 | branches in §7 |
| `gardening.escalate.stale_pr_blockers` | **not emitted** — none of the six is critical-path |
| `agent.cycle.completed` | `event_id=agent-cycle-completed-gardening-sweep-2`, `occurred_at=2026-12-13T14:23:04.290Z`, `pr_number=81`, `role=gardener`, `cost_class=operating`, `recommendations.close=[31,41,43,46,49,51]`, `recommendations.rebase=[]`, `comments_posted=6`, `backlog_added=[34]`, `backlog_remaining=true` |

### Comment URLs

| PR | Comment |
| ---: | --- |
| #31 | https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/31#issuecomment-7674002541 |
| #41 | https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/41#issuecomment-7674003257 |
| #43 | https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/43#issuecomment-7674004116 |
| #46 | https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/46#issuecomment-7674001111 |
| #49 | https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/49#issuecomment-7674004915 |
| #51 | https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/51#issuecomment-7674005732 |
