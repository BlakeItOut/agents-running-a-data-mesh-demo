# GARDENING_SWEEP_1 — first full pass

| Field | Value |
| --- | --- |
| **When (UTC)** | 2026-12-12T15:30Z |
| **Trigger** | `manual.gardening.sweep` (stand-up of gardening force) |
| **main SHA** | `c2bc2be` (`Log live Flink enrich RUNNING after deploy 48986857055 (#67)`) |
| **Deadline** | Sun Dec 13, 2026 11:59 PM PST (~30h remaining at sweep time) |
| **Gardener posture** | Report / groom / flag only — no feature merges, no deletes |
| **Doctrine note** | Ran under pre-compression idle threshold (**>12h**). [GARDENING.md](GARDENING.md) now compresses to **>30 minutes** idle, hourly doc/backlog, merge-triggered maturity, and `dataquality.*` consumption — apply that on sweep 2+. |

BACKLOG items opened or reshaped by this sweep are listed under [§ Backlog deltas](#backlog-deltas) and applied in [BACKLOG.md](BACKLOG.md).

---

## 1. Stale-PR sweep (`github.pr.idle` — then `event.pr.idle_12h`)

Open PRs at sweep time: **12**. Idle >12h (doctrine at sweep time): **10**. Fresh: **#68**, **#69**. Under the compressed **30m** rule, nearly every open PR except brand-new heads would be stale — re-run on sweep 2.

| PR | Idle | Title | Recommendation |
| ---: | ---: | --- | --- |
| [#30](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/30) | ~9813h | Real-Time Gaming Intelligence Platform | **Close** — pre-Detroit track; not on critical path |
| [#31](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/31) | ~2819h | Align project status with agent pipeline | **Close or supersede** — conflicts with Streamhouse steering docs; do not merge as-is |
| [#40](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/40) | ~14.4h | verify-gate + MATURITY.md + GATE.md | **Status: rebase & land** — maturity model needed for M3+ enforcement; `mergeable_state=dirty` |
| [#41](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/41) | ~14.2h | CYCLELOG steering-core (#35) | **Close** — bookkeeping superseded by later CYCLELOG rows on `main` |
| [#43](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/43) | ~14.2h | CYCLELOG/BACKLOG after DDOT #42 | **Close** — BACKLOG already marks #42 done; CYCLELOG moved on |
| [#34](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/34) | ~14.2h | Bitol ODPS/ODCS standards | **Status: still needed** — Transit Live real endpoints remain BACKLOG #5; rebase onto `main` (telemetry ODPS already landed via #47) |
| [#45](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/45) | ~14.1h | Opportunity Scan UI scaffold | **Status: critical-path** — delivers BACKLOG UI item; rebase & merge or re-cut |
| [#46](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/46) | ~13.8h | build-events layer | **Status: defer post-submit or slim** — valuable for loop automation; not submission-blocking vs C5/C8 |
| [#49](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/49) | ~13.5h | CYCLELOG for Terraform pipeline #48 | **Close** — superseded bookkeeping |
| [#51](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/51) | ~13.4h | CYCLELOG/BACKLOG portal dims #50 | **Close** — superseded; dims already marked done on `main` |
| [#68](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/68) | fresh | GATE_AUDIT + verify hardenings | Watch — may touch BACKLOG/VERIFY; coordinate |
| [#69](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/69) | fresh | Submission checklist | Watch — C8 helper; coordinate BACKLOG edits |

**Evidence:** `gh pr list` / GitHub API `updated_at` vs 2026-12-12T15:30Z UTC.

Gardeners did **not** post live PR comments in this first sweep (findings live here). Follow-up automation should emit `gardening.findings.stale_pr` / status-close text onto each idle PR under `github.pr.idle` (**30m** threshold going forward).

---

## 2. CYCLELOG consolidation

**Before:** 9 historical rows (2026-12-12), several narrating the Flink DDL fix cascade (#62–#66) plus a live RUNNING capstone.

**Action taken (compress, never delete):** Added a **Consolidated summaries** section to [CYCLELOG.md](CYCLELOG.md) rolling up:

- Ingest wire-up (#52)
- Flink code + deploy path (#53 → #55 → dialect fixes #56–#66 → live RUNNING via Actions `48986857055` / CYCLELOG #67)

Historical table rows left intact; token cells untouched.

**Open bookkeeping PRs to close (Blake):** #41, #43, #49, #51 — merging them would conflict and duplicate intent already reflected on `main`.

---

## 3. Doc-drift check

Cluster live checks: **UNVERIFIED in this workspace** (no `.env` / Confluent creds). Repo + public HTTP + Actions used instead. CYCLELOG cites live env `env-n9y8kv`, enrich RUNNING, Stream Lineage URL — treat as last known good, re-verify with CLI/MCP before submission claims.

| Source | Claim | Observed | Severity |
| --- | --- | --- | --- |
| [PLAN.md](PLAN.md) Current state | PRs #32–#35 **Open**; no live pollers / Flink / UI | #32/#33/#35 merged; pollers + Flink SQL/TF on `main`; enrich RUNNING per CYCLELOG; UI still only on open #45 | **High** |
| [PLAN.md](PLAN.md) | #34 open with PLACEHOLDER feed URLs | Still open; `data-products/` on `main` has only `telemetry/` (M2) — no Detroit Transit Live ODPS yet | **High** (matches BACKLOG #5) |
| [README.md](README.md) Architecture | "Raw Data (37 Topics)" + datagen Key Features | Terraform topics are Detroit transit (+ dims), not 37 datagen connectors | **High** |
| [README.md](README.md) License | Points at `LICENSE` | **No LICENSE file** on `main` | Medium |
| [docs/project/VISION_AND_STATUS.md](docs/project/VISION_AND_STATUS.md) | Phase 1 complete with 37 topics / datagen | Superseded by Streamhouse Detroit track; still reads as current vision | **High** (flag dead-surface) |
| [CLAUDE.md](CLAUDE.md) | 37 datagen templates / Phase 1 foundational | Partially stale vs Detroit-transit scaffold actually in `terraform/` | Medium |
| [DATA_SOURCES.md](DATA_SOURCES.md) | DDOT RT endpoints keyless protobuf | Rechecked 2026-12-12T15:30Z: vehicles/trips/alerts all HTTP **200** `application/x-google-protobuf` | OK |
| [DATA_SOURCES.md](DATA_SOURCES.md) | Open311 agency 507 keyless | HTTP **200**, sample `requested_datetime` 2026-12-12 (same day) | OK |
| [DATA_SOURCES.md](DATA_SOURCES.md) | Portal dim FeatureServer URLs | `data/dimensions/*.json` envelopes match pinned URLs; `retrieved_at` today | OK |
| [DATA_SOURCES.md](DATA_SOURCES.md) | QLINE S3 RT | `position_updates.pb` HTTP **200** (size 342) | OK |
| [CYCLELOG.md](CYCLELOG.md) | Open311 Kafka topic not in Terraform | Confirmed: `terraform/topics.tf` has transit + gtfs dims only; `ingest-pollers.yml` file-sinks Open311 | OK (known gap) |

---

## 4. Backlog grooming

**Deduped / reshaped:** Struck-through done items retained. Open work reordered by **deadline risk**. Every open item now has **lane** + **verify**.

**Critical path remaining (must-have):** Transit Live ODPS/ODCS (real endpoints) → UI scaffold → Streaming Agent / Lightning Tables → submission package (+ Blake business-problem).

**Not critical for form but blocking civic spine:** Open311 Kafka topic still absent from Terraform (file-sink only).

See updated [BACKLOG.md](BACKLOG.md).

---

## 5. Maturity re-verification (M3+)

| Product | Manifest | Claimed maturity | Result |
| --- | --- | --- | --- |
| Mesh Telemetry | `data-products/telemetry/mesh.telemetry.odps.yaml` | **M2** | Out of M3+ scope. Catalog/observe URLs still placeholders. |
| Detroit Transit Live | — | — | **Missing** on `main` (BACKLOG contracts item). |
| Detroit Opportunity Scan | — | — | Not started as ODPS. |
| build-events | only on PR #46 | — | Not on `main`. |

**M3+ inventory:** **none**. Re-verification **N/A** this sweep.

**Gap:** `MATURITY.md` / gate maturity enforcement live only on stale PR #40 — land or re-cut before any product claims M3+.

---

## 6. Feed-freshness watch

**Doctrine update:** later sweeps consume `dataquality.*` from the events backbone rather than owning HTTP polls. This sweep still used direct checks because the backbone was not yet the gardener primary tool.

### Public feeds (2026-12-12T15:30Z)

| Feed | Result |
| --- | --- |
| DDOT `/gtfsrt/vehicles` | 200, 7365 bytes, protobuf |
| DDOT `/gtfsrt/trips` | 200, 175228 bytes, protobuf |
| DDOT `/gtfsrt/alerts` | 200, 922 bytes, protobuf |
| Open311 `.../507/requests.json` | 200, 5 sample open requests (same-day timestamps) |
| QLINE `position_updates.pb` | 200, 342 bytes |

### Producer evidence

| Check | Result |
| --- | --- |
| `ingest-pollers` workflow | **active** (`.github/workflows/ingest-pollers.yml`, cron `*/30 * * * *`) |
| Actions runs for `ingest-pollers` | **0 runs** in repo history (`gh` / Actions API) |
| Last CYCLELOG produce proof | #52: vehicles=38 retained — **stale relative to 2h SLO**; not reproduced this sweep |
| Open311 → Kafka | Explicitly file-sink only until civic topic exists |

**Verdict:** Public feeds are fresh; **producer path is not leaving fresh evidence**. Treat as `event.ingest.stale`. Demo cluster may still hold older messages — unverified here.

---

## 7. Dead-surface cleanup (flag for Blake — no deletes)

### Branches (remote) without a fresh critical-path purpose

| Branch | Note |
| --- | --- |
| `feat/data-product-real-time-gaming-intelligence-platform` | Orphan companion to stale #30 |
| `feat/data-product-real-time-gaming-intelligence-platform-20251029-185246` | Head of #30 |
| `feat/discovery-agent` | Pre-steering; no open PR |
| `fix/implementation-agent-pr-creation` | Pre-steering; no open PR |
| `cursor/cyclelog-steering-core-26db` etc. | Heads of close-recommended bookkeeping PRs #41/#43/#49/#51 |
| `cursor/align-status-docs-with-code-906d` | Head of #31 |

Merged Flink fix branches appear already removed from remotes — good.

### Workflow artifacts (spent / intermediate)

Recent Actions artifacts include many `mesh-telemetry` uploads from verify-gate, plus `terraform-state` / `flink-statements-*` from **failed** intermediate Flink deploys (`48986365494`, `48986695550`, …). **Flag for Blake** to prune when safe; gardeners do not delete. Keep the successful enrich run evidence (`48986857055`) and current `terraform-state` needed by ingest.

### Superseded files (still presented as current)

| Path | Why flag |
| --- | --- |
| `docs/project/VISION_AND_STATUS.md` | 37-datagen Phase-1 narrative; conflicts with STEERING/PLAN Detroit track |
| README "37 Topics" / datagen feature blocks | Same drift |
| `agents/` human-approval pipeline framing in README | Parallel legacy demo path; not Streamhouse critical path |

---

## Backlog deltas

Added/reshaped open items (see [BACKLOG.md](BACKLOG.md)):

1. Land or re-cut maturity/GATE docs (#40) before M3 claims  
2. Detroit Transit Live ODPS/ODCS with real DDOT endpoints  
3. Rebase/land UI scaffold (#45)  
4. Streaming Agent and/or Lightning Tables proof  
5. Restore fresh `ingest-pollers` evidence (schedule/manual) while cluster live  
6. Open311 civic topic decision (Terraform add vs document file-sink-only for submit)  
7. PLAN/README/VISION doc-drift patch  
8. Blake: close superseded PRs/branches/artifacts listed above  
9. Submission package (C8) + Blake business-problem (**HUMAN**)

---

## Gate notes for this gardening PR

| Check | Result |
| --- | --- |
| ODPS / ODCS | SKIP — no manifest edits |
| Terraform | SKIP — no `.tf` edits |
| DDOT feeds | PASS — rechecked as part of feed-freshness (see above) |
