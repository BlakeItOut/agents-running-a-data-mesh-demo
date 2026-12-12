# GARDENING — always-on maintenance cycles

Gardeners keep the path straight while builders accelerate.

They **report, groom, and flag**. They never merge feature code. They never delete branches, files, artifacts, or history — they flag spent surfaces for Blake.

Builders take [BACKLOG.md](BACKLOG.md) units per [CYCLES.md](CYCLES.md). Gardeners run the cycles below on **named triggers**, write findings into a sweep note (or reopen this file's checklist), and land **BACKLOG** items for anything that needs a builder or a Blake decision.

## Hard rules

| Rule | Meaning |
| --- | --- |
| No feature merges | A gardener opens gardening PRs only (docs, backlog grooming, cyclelog compression, flags). Never land product/feature code under a gardening hat. |
| No deletes | Never `git push --delete`, never remove workflow artifacts, never erase CYCLELOG rows, never destroy cloud resources. Flag for Blake. |
| Evidence over vibes | Every finding cites a command, PR URL, workflow run, HTTP check, or file path + timestamp. |
| One sweep artifact | Each full pass produces or updates a `GARDENING_SWEEP_N.md` (N increments) and patches [BACKLOG.md](BACKLOG.md). |
| Compress, don't erase | CYCLELOG consolidation shortens or summarizes bookkeeping; historical rows stay. |

## Trigger model

Each cycle is an **event- or schedule-triggered agent run**. Until automation wires these to Actions / build-events, a gardener may run them manually — but must still record the **named trigger** that would have fired.

| Trigger name | Kind | Fires when |
| --- | --- | --- |
| `schedule.gardening.4h` | schedule | Every 4 hours (UTC) |
| `schedule.gardening.daily` | schedule | Daily 06:00 UTC |
| `event.pr.idle_12h` | event | An open PR's `updated_at` ages past 12h with no new push/comment from maintainers |
| `event.pr.merged` | event | Any PR merges to `main` (also wakes builders per CYCLES; gardeners only touch bookkeeping/hygiene) |
| `event.gate.red` | event | `verify-gate` fails on `main` or on a critical-path PR |
| `event.ingest.stale` | event | No successful `ingest-pollers` evidence within the freshness SLO (see Feed-freshness) |
| `event.product.m3_claim` | event | An ODPS manifest claims maturity `M3` or `M4` (new or raised) |
| `manual.gardening.sweep` | manual | Blake or an agent invokes a full or single-cycle sweep |

---

## Cycles

### 1. Stale-PR sweep

| | |
| --- | --- |
| **Trigger** | `event.pr.idle_12h` (primary); also `schedule.gardening.4h` |
| **Scope** | All open PRs. Idle = no `updated_at` change for **>12 hours**. |
| **Output** | For each idle PR: a **status comment** (progress / blockers / rebase need) **or** a **close recommendation** (superseded, abandoned, or forever-dirty). Record the same in the sweep note. Do not close or merge. |
| **Verify** | `gh pr list --state open` + idle hours vs UTC now; cite PR numbers and last `updated_at`. |

### 2. CYCLELOG consolidation

| | |
| --- | --- |
| **Trigger** | `event.pr.merged` when the PR only touches bookkeeping; also `schedule.gardening.daily` |
| **Scope** | [CYCLELOG.md](CYCLELOG.md) rows and any open bookkeeping-only PRs that would append duplicate or conflict-prone lines. |
| **Output** | Compressed summaries (e.g. roll-up of a fix cascade) **above** the historical table; optional backlog items to close superseded bookkeeping PRs. **Never delete or rewrite historical rows** (token columns stay additive-only per CYCLELOG rules). |
| **Verify** | Row count before/after unchanged for the history table; new summary section present; no invented token numbers. |

### 3. Doc-drift check

| | |
| --- | --- |
| **Trigger** | `schedule.gardening.daily`; also `event.pr.merged` after plan/infra/docs-affecting merges |
| **Scope** | Claims in [README.md](README.md), [DATA_SOURCES.md](DATA_SOURCES.md), and [PLAN.md](PLAN.md) re-checked against the **live repo tree** and **live cluster** (CLI/MCP/Actions evidence when credentials exist; otherwise mark cluster claims `UNVERIFIED` and backlog them). |
| **Output** | Drift table (claim → observed → severity). BACKLOG items for material drift. Flag only — do not "fix" product docs inside a sweep unless the gardening PR's sole job is a declared doc-drift patch. |
| **Verify** | File paths + `git` / HTTP / workflow citations with timestamps. |

### 4. Backlog grooming

| | |
| --- | --- |
| **Trigger** | `schedule.gardening.4h`; also after every gardening sweep |
| **Scope** | Entire [BACKLOG.md](BACKLOG.md). |
| **Output** | Deduped list; **deadline-risk ordering** (submission **Sun Dec 13, 2026 11:59 PM PST**); every open item has a **lane** (A platform / B contracts+UI / C ingest / D agent/tables / G garden / H human) and a **verification step**. Done items stay struck through. |
| **Verify** | No duplicate open intents; top unblocked item is critical-path; each open row names lane + verify. |

### 5. Maturity re-verification

| | |
| --- | --- |
| **Trigger** | `event.product.m3_claim`; also `schedule.gardening.daily` |
| **Scope** | ODPS products under `data-products/**` whose `customProperties.maturity` is **M3 or M4**. (Levels defined in open [PR #40](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/40) `MATURITY.md` until that lands on `main`.) |
| **Output** | Per-product evidence re-check: live flow, feed/DQ evidence, lineage URL or CLI/MCP read-back. Failures → backlog demote/fix items; never silently lower maturity in-place without a dedicated PR. |
| **Verify** | Manifest path + claimed level + evidence commands/URLs + pass/fail. If no M3+ products exist, record **N/A** with inventory of current levels. |

### 6. Feed-freshness watch

| | |
| --- | --- |
| **Trigger** | `schedule.gardening.4h`; `event.ingest.stale` |
| **Scope** | DDOT GTFS-RT (`/vehicles`, `/trips`, `/alerts`) and Open311 agency **507**; plus **producer runs** (`ingest-pollers` workflow and any logged produce/verify evidence). |
| **SLO** | Public feeds: HTTP 2xx + non-empty protobuf/JSON on check. Producer: at least one **successful** `ingest-pollers` (or equivalent) leaving fresh evidence within **2 hours** while the demo cluster is intended to be live. |
| **Output** | Freshness table; backlog items for dead schedules, missing civic topics, or stale producer evidence. |
| **Verify** | `curl`/`tools/verify/check_ddot_feeds.sh` + `gh run list --workflow=ingest-pollers.yml` (or documented substitute). |

### 7. Dead-surface cleanup

| | |
| --- | --- |
| **Trigger** | `schedule.gardening.daily` |
| **Scope** | Remote branches whose PRs merged or closed; orphan feature branches; spent workflow artifacts; superseded docs/files still presented as current. |
| **Output** | Flag list for **Blake** (branch names, artifact names/ids, file paths). No deletions by the gardener. |
| **Verify** | `git ls-remote --heads` / `gh api .../branches` vs open PRs; Actions artifacts list; doc paths cited. |

---

## Sweep procedure (full pass)

1. Note UTC timestamp and git SHA of `main`.
2. Run cycles **1 → 7** (or the subset the trigger names).
3. Write `GARDENING_SWEEP_N.md` with findings per cycle.
4. Patch [BACKLOG.md](BACKLOG.md) (groom + add items the sweep surfaced).
5. Optionally append a one-line CYCLELOG summary pointer (gardening is not a builder unit; use a sweep note reference rather than inventing gate results).
6. Open **one gardening PR**. Do not merge it yourself.

## References

- Builder loop: [CYCLES.md](CYCLES.md)
- Ordered work: [BACKLOG.md](BACKLOG.md)
- Mission: [STEERING.md](STEERING.md)
- Gate: [VERIFY.md](VERIFY.md)
- First sweep: [GARDENING_SWEEP_1.md](GARDENING_SWEEP_1.md)
