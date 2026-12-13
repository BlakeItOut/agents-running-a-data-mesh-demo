# DISPATCHER — event-driven cloud-agent actuator

Turns ops events into Cursor cloud-agent runs. Gardeners and builders still consume events ([events/DESIGN.md](events/DESIGN.md), [GARDENING.md](GARDENING.md)). This workflow is the actuator that was stubbed in `cycle-dispatch-stub.yml`. The stub stays manual and hard-disabled.

Script: [`tools/dispatcher/dispatch.py`](tools/dispatcher/dispatch.py)
Workflow: [`.github/workflows/dispatcher.yml`](.github/workflows/dispatcher.yml)

## Triggers

| Trigger | GitHub event | What runs |
| --- | --- | --- |
| PR merged | `pull_request` `types: [closed]`, job only when `merged == true` | Read [BACKLOG.md](BACKLOG.md) and [STEERING.md](STEERING.md). Launch the next launchable backlog item as a `builder` (`startingRef: main`). |
| verify-gate completed | `workflow_run` on workflow `verify-gate`, and `check_suite` `completed` when that suite's check runs include the `verify-gate` job | Failure on a pull request launches a `gate-fixer` on that PR's head branch (`workflow_run` only). Success records `skipped` / `gate_passed`. A red `push` to `main` is `skipped` / `red_main_owned_by_revert_system` — [REVERTS.md](REVERTS.md) owns that path. Either completion also runs the [merge sweep](#merge-sweep). A check suite that is not verify-gate prints `skipped reason=not_verify_gate` and exits 0 before hydrate. |
| Every 15 minutes during the build window | `schedule` cron `*/15 * * * *` | Backstop for the merge sweep, not a reason to launch a merge agent. While `hours_to_deadline > 0` (deadline **Sun Dec 13, 2026 11:59 PM PST**): an active `billing.runrate_below_target` (two consecutive build `variance_pct < 0`, not cleared by a later non-negative `billing.runrate` or `billing.runrate_evaluated`) launches one extra builder, unless that signal's `source` is `run-rate-governor.escalation` — the governor already `workflow_dispatch`es this workflow for those. After the deadline builder launches record `skipped` / `outside_build_window`. The merge sweep still runs. |
| Run-rate governor | `workflow_dispatch` with `trigger=governor` from [`.github/workflows/run-rate-governor.yml`](.github/workflows/run-rate-governor.yml) | Launch up to `launch_cap` (default 1) of the `backlog_items` keys, in order, skipping in-flight and non-launchable items. Build envelope exhausted, the revert-rate pause, and the deadline still skip the launch. This is the only build actuator for a governor signal. |
| Manual | `workflow_dispatch` | `trigger` is `auto`, `pr_merged`, `gate_failed`, `schedule`, `governor`, or `merge_sweep`. `dry_run` defaults to **true** so a click does not call the API or merge. Set `dry_run` false to launch, and for `merge_sweep` to merge, for real. |

`auto` follows `GITHUB_EVENT_NAME`. With no event (a local run), `auto` evaluates the merge path so `python3 tools/dispatcher/dispatch.py --dry-run` shows the next backlog item.

Closed-without-merge does not start the job.

The schedule keeps firing after the deadline because GitHub cron has no end date. The script exits 0, so it does not error-loop.

## Gates (before every launch)

Applied in order. A skip is not a launch.

1. **Revert-rate budget pause** ([STEERING.md](STEERING.md), [REVERTS.md](REVERTS.md)). Rolling 7-day rate from `tools/reverts/compute_metrics.py`, compared to `REVERT_RATE_BUDGET_ROLLING_7D` (0.01, under 1%). Also paused when `artifacts/build-events/auto-merge-pause.json` has `paused: true`, or an open issue carries `auto-merge-paused`, unless that issue also carries `auto-merge-reauthorized`. While paused, a launch is **skipped** `reason=revert_rate_budget`. The merge sweep emits `github.merge.paused` and, on a measured breach, calls `tools/reverts/check_budget_and_pause.py` to disable auto-merge and keep the escalation issue. An unreadable rate halts merges with `revert_rate_unknown` and does not merge.
2. **Two-failure rule.** The same PR (distinct `github.gate.failed` run ids in ops events or `build-event:github.gate.failed run:{id}` comments, or label `cycle-escalated`) or the same backlog item (`<!-- dispatcher-item: KEY -->`, or a prior `agent.dispatcher.escalated` for that key) failed the gate twice. Decision **escalated**. Open an issue titled `agent.cycle.escalated: PR #N failed verify-gate twice` (or the backlog-item form), label `cycle-escalated`, assignee BlakeItOut. Do not launch a fixer. If that issue is already open, **skipped** `already_escalated`.
3. **BUDGET.md envelopes** (token run rate, not the Confluent $400 — Cursor agents are outside that credit).
   - `builder` launches need `hours_to_deadline > 0` and a build envelope that is not exhausted. An unknown reservoir (no Layer 2 snapshot yet) is **not** treated as exhausted — `compute_runrate` avoids that cold-start false alarm.
   - `gate-fixer` and `fleet` are `operating`. They run inside the window even when the build envelope is exhausted. The operating reserve is protected from the build fleet; it is not a ban on fixers.
   - After the deadline every launch is **skipped** `outside_build_window`.

Other skip reasons: `already_decided`, `already_in_flight` (open PR or a ledger marker newer than 3 hours carries `dispatcher-item`), `backlog_marked_close` (BACKLOG names that PR as close/superseded — the merge sweep will not land it), `no_unblocked_backlog_item`, `no_pending_triggers`, `github_unavailable`, `gate_passed`, `gate_not_failed`, `pr_unresolved`, `pr_head_unknown`, `missing_cursor_api_key`, `api_error`.

## Merge sweep

Script: [`tools/dispatcher/merge_sweep.py`](tools/dispatcher/merge_sweep.py). Contract: [STEERING.md](STEERING.md#merge-autonomy).

Runs on verify-gate `workflow_run`, on a `check_suite` that contains the `verify-gate` job, on the 15-minute schedule, and on `workflow_dispatch` trigger `merge_sweep`.

For each open PR the sweep either enables squash auto-merge on an agent PR whose verify-gate succeeded on the current head (`github.merge.enabled`), squash-merges a CLEAN PR that is already armed or is not an agent PR (`github.pr.merged`), or skips (`agent.dispatcher.skipped` plus `reason`). `UNSTABLE` is not armed. A budget halt emits `github.merge.paused` and `agent.cycle.escalated` and merges nothing. The sweep also emits `agent.cycle.started` and `agent.cycle.completed` for the pass. The workflow step summary is the same table.

It never merges its own PR. It re-reads the head SHA before calling the merge API and passes that SHA, so a push after the gate run it read does not land. Dry-run prints `would_merge` / `would_enable_auto_merge` and does not call those APIs. `CURSOR_API_KEY` is not required for the sweep. The Actions token needs `contents: write`.

```bash
python3 tools/dispatcher/dispatch.py --dry-run --trigger merge_sweep --revert-rate 0
```

HUMAN items, items whose `**Verify:**` line starts with `done`, and `swarm` / `arena` modes are not launchable. The Done section is ignored. Struck lines (`~~`) are ignored. `**Verify:** not done` stays launchable.

## Decisions

Every decision is an ops envelope on the PR #76 file sink `artifacts/ops-events/ops-events.jsonl` (`detroit.transit.ops.events` when Kafka credentials exist is a separate producer path; this script writes the file sink with `ops_events.make_event`).

| Decision | Event type | When |
| --- | --- | --- |
| launched | `agent.dispatcher.launched` | A cloud agent was requested (or would be, in dry-run) |
| skipped | `agent.dispatcher.skipped` | `payload.reason` says why |
| escalated | `agent.dispatcher.escalated` | Two failures or a green PR still idle after a nudge. Also opens the GitHub issue. |

`agent.dispatcher.escalated` wakes the escalation gardener (`GARDENER_TRIGGERS`). Launched events are records, not a second wake, so the actuator does not call itself.

Payload fields: `decision`, `reason`, `dispatch_trigger`, `role`, `cost_class`, `consumer`, `backlog_item`, `starting_ref`, `dry_run`, `idempotency_key`, `evidence_url`. No secrets.

The workflow uploads that JSONL as artifact `ops-events-dispatcher-<run_id>`. `--hydrate` (on in Actions) reads recent dispatcher, billing, and cycle-event artifacts so run-rate and failure counts survive a fresh runner.

## API

```
POST https://api.cursor.com/v1/agents
Authorization: Bearer $CURSOR_API_KEY
Content-Type: application/json

{
  "prompt": { "text": "<role, backlog item or PR, steering constraints>" },
  "repos": [
    {
      "url": "https://github.com/BlakeItOut/agents-running-a-data-mesh-demo",
      "startingRef": "main"
    }
  ]
}
```

`startingRef` is `main` for a new backlog item and the PR head branch for a fixer or an idle-PR fleet nudge. The agent opens its own PR and does not merge it.

A non-2xx response is **skipped** `api_error`. Stdout is one line: `Cursor API call failed; dispatcher skipped launch (fail-soft).` Exit 0.

## Dry-run

Prints intended launches and writes decision events with `payload.dry_run: true`. Does not call the API, open issues, or comment.

```bash
python3 tools/dispatcher/dispatch.py --dry-run --trigger pr_merged --no-github --revert-rate 0
python3 tools/dispatcher/dispatch.py --dry-run --trigger schedule --no-github --revert-rate 0
python3 tools/dispatcher/dispatch.py --dry-run --trigger gate_failed --pr 80 --no-github --revert-rate 0
```

Stdout lines look like:

```
DRY-RUN: {"decision":"launched","reason":"next_backlog_item",...}
DRY-RUN: POST https://api.cursor.com/v1/agents repos[0].startingRef=main (not called)
```

`--revert-rate` overrides the git computation for a hermetic check. Omit it to use `git log` on HEAD (the workflow checks out full history).

## Missing secret

`CURSOR_API_KEY` comes from the repository Actions secret. When it is unset or empty on a live run, stdout is exactly one line and the process exits 0:

```
CURSOR_API_KEY secret is not set; dispatcher skipped launch (fail-soft).
```

Each intended launch is recorded as `agent.dispatcher.skipped` with `reason=missing_cursor_api_key`. The workflow is not failed, so `schedule` and `workflow_run` do not error-loop. Escalation issues for an already-decided two-failure still open; they do not need the Cursor key.

## One manual step

Blake adds the repository secret **`CURSOR_API_KEY`** (a Cursor user API key) under GitHub → Settings → Secrets and variables → Actions. Nothing else is required. Do not commit the key. Until the secret exists, merges and gate failures fail soft as above and the loop starts launching on the next event after the secret is saved.

`workflow_run` only fires once this file is on the default branch. The first merged copy of this workflow can run on its own merge; without the secret that run fail-softs and records the skip.
