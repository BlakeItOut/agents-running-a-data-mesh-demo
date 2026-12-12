# Build-event dispatcher design

How a build event launches the **next** agent cycle — without polling.

This document is the design for wiring `cycle.completed` / `cycle-ready` (and later Kafka `detroit.mesh.build.events`) into an agent launch. **Automatic dispatch is not enabled in this PR.** The workflow stub is `workflow_dispatch` only and disabled by default.

## Event → cycle launch

```
GitHub PR / verify-gate
        │
        ▼
 cycle-events-*.yml          # materialize labels, CYCLELOG, issues
        │
        ▼
 build event semantics       # pr.*, gate.*, cycle.*, budget.spent
        │
        ├──► (today) human/agent reads cycle-ready / escalation issue
        │
        └──► (next) dispatcher ──► repository_dispatch and/or Cursor Cloud Agents API
                                      │
                                      ▼
                               next BACKLOG cycle agent
```

| Trigger (CYCLES.md) | Event `type` | Workflow / side effect | Dispatcher input |
| --- | --- | --- | --- |
| Merged PR spawns next cycle | `pr.merged` → `cycle.completed` | `cycle-events-pr.yml` appends CYCLELOG; `cycle-ready` if body names next BACKLOG | Prompt = next BACKLOG item + CYCLES protocol |
| Red gate wakes a fixer | `gate.failed` | `cycle-events-gate.yml` labels + comments | Prompt = fix PR #N + failing checks |
| Same item fails twice | `cycle.escalated` | Escalation **issue** assigned to `BlakeItOut` | **No agent** — human exception queue |
| Gate green | `gate.passed` | Clears `gate-failed`; comment | Optional auto-merge already handles merge |
| PR opened | `pr.opened` | Labels ensured; tracking comment | None |
| PR closed (unmerged) | `pr.closed` | Comment only | None |
| Spend logged | `budget.spent` | (future publisher from BUDGET ledger updates) | None / budget auditor |

## Launch mechanisms (choose at enable time)

### A. GitHub `repository_dispatch`

1. Dispatcher workflow (or external relay) receives `cycle-ready` / `gate.failed`.
2. It POSTs `repository_dispatch` with `event_type: cycle-start` and a client payload (`backlog_item`, `pr_number`, `event_id`).
3. A consumer workflow `on: repository_dispatch` starts the builder agent path your org uses.

**Secret (placeholder name only):** `CYCLE_DISPATCH_TOKEN` — a fine-scoped PAT or GitHub App token with `repo` dispatch rights. **Do not commit a value.** Store as a repository secret when enabling.

### B. Cursor Cloud Agents API

1. Dispatcher reads the next BACKLOG item from the `cycle-ready` comment / event payload.
2. It calls the Cursor Cloud Agents API to create an agent run on this repo with the cycle prompt (STEERING / CYCLES / VERIFY).
3. The agent opens its own PR; it never merges itself.

**Secret (placeholder name only):** `CURSOR_API_KEY` — repository secret. **Never place a real key in the repo, PR body, logs, or event `payload`.**

Either path may also publish the same envelope to Kafka topic `detroit.mesh.build.events` once the Confluent cluster exists (see `data-products/build-events/`).

## Enablement checklist (out of band)

1. Add repo secret `CURSOR_API_KEY` and/or `CYCLE_DISPATCH_TOKEN` (values only in GitHub Secrets UI).
2. Set repository variable `CYCLE_DISPATCH_ENABLED=true`.
3. Edit `.github/workflows/cycle-dispatch-stub.yml`: keep `workflow_dispatch` until trusted; then optionally add `repository_dispatch` / watchers for `cycle-ready`.
4. Confirm least-privilege permissions; still no secrets in git.

## Explicit non-goals for this PR

- No automatic agent launch on merge or gate failure.
- No cloud spend, no `terraform apply`, no real API keys.
- No stacked PRs; dispatcher consumers must branch from `main` only.
