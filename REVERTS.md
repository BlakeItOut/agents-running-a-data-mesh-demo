# REVERTS — merge revert metrics and ledger

Source of truth for **how often main is undone**, how fast, and how much of that undo is automated.

**Doctrine:** metrics are computed on **events**, not a daily job. Every merge emits the ledger fields below; the rolling revert rate must be **recomputable at any moment** from the ops event stream **and** git history. Seed numbers and offline recomputation use git log; the live loop uses the event stream written by CI.

Companion policy: [STEERING.md](STEERING.md) (revert-rate budget). Cycle protocol: [CYCLES.md](CYCLES.md). Gate: [VERIFY.md](VERIFY.md). Events backbone: [data-products/build-events/](data-products/build-events/) on topic `detroit.transit.ops.events` (ODCS canonical types are namespaced: `github.pr.merged`, `github.revert.*`, `agent.cycle.escalated`).

---

## Event stream

Envelope shape matches the build-events / ops-events product (`event_id`, `type`, `occurred_at`, `repo`, `pr_number`, `actor`, `payload`). Local JSON Lines sinks: `artifacts/build-events/events.jsonl` (CI artifact `mesh-build-events` from `tools/reverts/`) and `artifacts/ops-events/ops-events.jsonl` (ops emitters).

| Type (CI short name) | Canonical ODCS type | When | Payload fields for this ledger |
| --- | --- | --- | --- |
| `pr.merged` | `github.pr.merged` | Every PR landing on `main` (push range) | `sha`, `subject`, `kind` (`merge`\|`squash`), `is_revert_landing`, `automated`, optional `gate_run_url` |
| `revert.opened` | `github.revert.opened` | Auto-revert workflow opens an `automated-revert` PR | `reverted_sha`, `confidence`, `evidence_url` / `gate_run_url`, `revert_pr_url`, `limitation` |
| `revert.merged` | `github.revert.merged` | A revert landing merges to `main` | same ledger fields as `pr.merged` + `reverted_sha` when known |
| `cycle.escalated` | `agent.cycle.escalated` | Rolling 7d revert rate **>** budget | `reason=revert_rate_budget`, rates, `action=auto_merge_paused`, `evidence_url` |

`tools/reverts/` emits the **short names** today (budget math and pause path depend on them). Gardeners and ODCS consumers use the **canonical namespaced** types; treat short names as aliases until dual-write lands.

```bash
# Emit merge events for a push range (CI does this on every push to main)
python3 tools/reverts/emit_merge_events.py --before <before_sha> --after <after_sha>

# Recompute rate from git (+ optional events log) and pause auto-merge on breach
python3 tools/reverts/check_budget_and_pause.py --ref main --budget 0.01
```

**Budget-breach reaction (same cycle):** crossing the budget emits `cycle.escalated` immediately, disables auto-merge on open PRs, and opens/keeps an escalation issue labeled `auto-merge-paused` — no waiting for a human to notice a dashboard.

---

## Metric definitions

### Merge (denominator unit)

A **merge** is a GitHub PR landing recorded on `main` as a **merge commit** whose subject matches:

```text
Merge pull request #<n> from <branch>
```

```bash
git log main --merges --pretty=format:'%H %cI %s' | grep 'Merge pull request #'
```

**Not counted as merges:** non-PR octopus/sync merges (e.g. `Merge origin/main`, `Merge branch 'main' into …`).

**Squash/rebase landings** (`Subject (#n)` on a single-parent commit) appear in this repo and are **eligible for automated revert** as PR landings, but they are **out of band** for the classic merge-commit revert-rate denominator below. Track them with:

```bash
git log main --no-merges --pretty=format:'%H %cI %s' | grep -E '\(#[0-9]+\)$' | grep -v '^Revert '
```

### Revert commit

A **revert commit** is a non-merge commit whose subject matches `^Revert ` (GitHub / `git revert` form `Revert "<original subject>"`).

```bash
git log main --no-merges --pretty=format:'%H %cI %s' --grep='^Revert '
```

### Reverted merge (numerator)

A merge **M** is a **reverted merge** when a revert commit undoes content that **M** introduced (the reverted subject’s original commit is reachable from `M` but not from `M`’s first parent). Reproducible via:

```bash
python3 tools/reverts/compute_metrics.py --ref main
```

Revert-PR merges (`Merge pull request #… from …/revert-…`) are still **merges** in the denominator; they are not themselves “reverted merges” unless later reverted.

### Revert rate

\[
\text{revert rate} = \frac{\text{reverted merges}}{\text{total merges}}
\]

Reported for two windows:

| Window | Rule |
| --- | --- |
| **Rolling 7-day** | Denominator = PR merge commits with committer date in \([now-7d,\ now]\). Numerator = those merges that have been reverted (revert may land after the window; membership is by **merge** time). |
| **Since project start** | Same ratio over all PR merge commits on `main` since the first commit. |

```bash
# Rolling 7-day merge count
git log main --merges --since='7 days ago' --pretty=format:'%s' | grep -c '^Merge pull request #'

# Lifetime merge count
git log main --merges --pretty=format:'%s' | grep -c '^Merge pull request #'

# Lifetime revert-commit count
git log main --no-merges --pretty=format:'%s' | grep -c '^Revert '
```

### Automated-revert share

\[
\text{automated-revert share} = \frac{\text{automated reverts}}{\text{total reverts}}
\]

An **automated revert** is a revert commit (or its landing PR) produced by `.github/workflows/verify-gate.yml`’s `open-automated-revert` job: branch `automated-revert/<sha>`, label `automated-revert`, body cites the failing gate run URL. Historical reverts before that workflow are **human**.

### Time-to-revert

For each reverted merge **M** with revert commit **R**:

\[
\text{time-to-revert}(M) = t(R) - t(M)
\]

using committer timestamps. Aggregate as avg / median / min / max over samples.

```bash
python3 tools/reverts/compute_metrics.py --ref main --json
```

---

## Attribution limitation (automated path)

A single red verify-on-main run **cannot** always name the offending merge:

- The push that made the gate red may contain **multiple** PR landings.
- The gate is not re-run per intermediate SHA (no bisect in CI).

**Safest variant implemented:** `tools/reverts/identify_revert_target.py` selects the **tip-most** recognizable PR landing in `before..after` (merge commit or squash `(#n)`). Confidence is `high` only when the range contains exactly one PR landing; otherwise `low` and the PR body states the limitation. If the range has **zero** PR landings, automation **skips** opening a revert and leaves escalation to humans/agents.

Never force-push. Never push the revert commit directly to `main` — only open a labeled PR.

---

## Seed snapshot (computed from git log)

**As of:** `2026-12-12T15:33:46Z` (UTC)  
**Project start:** `2025-10-04T23:36:15-04:00` (`first commit`)  
**Ref:** `origin/main` at seed time

### Commands used

```bash
git log origin/main --reverse --pretty=format:'%cI %s' | head -1
git log origin/main --merges --pretty=format:'%s' | grep -c '^Merge pull request #'
git log origin/main --no-merges --pretty=format:'%s' | grep -c '^Revert '
git log origin/main --merges --since='7 days ago' --pretty=format:'%s' | grep -c '^Merge pull request #'
git log origin/main --no-merges --since='7 days ago' --pretty=format:'%s' | grep -c '^Revert '
python3 tools/reverts/compute_metrics.py --ref origin/main
```

### Numbers

| Metric | Value |
| --- | ---: |
| PR merge commits (lifetime) | 45 |
| Revert commits (lifetime) | 3 |
| Reverted feature merges (lifetime) | 3 |
| **Revert rate (since project start)** | **3 / 45 = 6.67%** |
| PR merge commits (rolling 7d) | 19 |
| Reverted merges among those 7d landings | 0 |
| **Revert rate (rolling 7d)** | **0 / 19 = 0%** |
| Automated reverts | 0 |
| **Automated-revert share** | **0 / 3 = 0%** |
| Time-to-revert avg | 407.85 h (~17.0 d) |
| Time-to-revert median | 407.76 h |
| Time-to-revert min / max | 407.62 h / 408.17 h |
| Squash PR landings (out-of-band count) | 9 |

### Historical reverted merges (seed ledger)

| Merged | Merge | Revert commit | Revert landed | Time-to-revert | Automated? |
| --- | --- | --- | --- | ---: | --- |
| 2025-10-06 | [#4](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/4) `aac5845` Fix webhook redirect | `8553121` | 2025-10-23 (via [#5](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/5)) | 407.62 h | no (human) |
| 2025-10-06 | [#3](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/3) `71c9b48` cleanup-presentation-content | `7bd1f7e` | 2025-10-23 (via [#6](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/6)) | 407.76 h | no (human) |
| 2025-10-06 | [#2](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/2) `707d5c2` feat/sliding | `4869ae2` | 2025-10-23 (via [#7](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/7)) | 408.17 h | no (human) |

---

## Ledger (append-only)

Every revert — **human or automated** — gets a row here **and** a matching [CYCLELOG.md](CYCLELOG.md) row in the **same cycle** ([STEERING.md](STEERING.md)).

| date (UTC) | reverted merge / PR | revert PR | automated? | failing gate run | time-to-revert | notes |
| --- | --- | --- | --- | --- | ---: | --- |
| 2025-10-23 | #4 `aac5845` | #5 | no | n/a (pre-gate) | 407.62 h | seed |
| 2025-10-23 | #3 `71c9b48` | #6 | no | n/a (pre-gate) | 407.76 h | seed |
| 2025-10-23 | #2 `707d5c2` | #7 | no | n/a (pre-gate) | 408.17 h | seed |

---

## Tooling

| Path | Role |
| --- | --- |
| `tools/reverts/events.py` | Build-event envelope helpers (`pr.merged`, `revert.*`, `cycle.escalated`) |
| `tools/reverts/emit_merge_events.py` | Emit merge/revert.merged events for a push range |
| `tools/reverts/emit_named_event.py` | Emit one named event (used for `revert.opened`) |
| `tools/reverts/check_budget_and_pause.py` | Recompute rate; on breach emit escalation + pause auto-merge |
| `tools/reverts/compute_metrics.py` | Recompute rates / time-to-revert from git |
| `tools/reverts/identify_revert_target.py` | Pick safest revert target after red main |
| `tools/reverts/open_revert_pr.sh` | Branch + `git revert` + PR + `revert.opened` |
| `.github/workflows/verify-gate.yml` | PR gate + push-to-main gate + event emit + budget pause + auto-revert |
