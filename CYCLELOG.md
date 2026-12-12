# CYCLELOG

One line per completed cycle after merge.

## Entry format

Base columns (unchanged for historical rows):

`date | unit | PR | gate result`

**Additive** token-accounting columns (append when known; do not rewrite history):

`tokens_in | tokens_out | model | est_cost_usd`

Full header for new rows:

| date | unit | PR | gate result | tokens_in | tokens_out | model | est_cost_usd |
| --- | --- | --- | --- | ---: | ---: | --- | ---: |

- `tokens_in` / `tokens_out` — agent-run token counts for the cycle’s primary builder (sum if multiple runs).
- `model` — model id used for that run (or primary run).
- `est_cost_usd` — estimated USD for those tokens (not Confluent envelope spend).
- Leave token cells blank when unknown; never invent numbers.

PR bodies should mirror the same four fields under a **Token accounting** heading (see [CYCLES.md](CYCLES.md) and [OBSERVABILITY.md](OBSERVABILITY.md)).

## Log

| date | unit | PR | gate result | tokens_in | tokens_out | model | est_cost_usd |
| --- | --- | --- | --- | ---: | ---: | --- | ---: |
| 2026-12-12 | portal dimension loaders (schools, DDOT stops, parcels spine) | #50 | PASS (local: ODPS/ODCS SKIP, Terraform PASS, DDOT PASS; CI verify-gate success). Note: merged immediately via mistaken merge API while enabling auto-merge — violated builder no-self-merge; escalated on PR. | | | | |
