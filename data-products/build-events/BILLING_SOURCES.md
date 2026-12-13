# Billing telemetry — three-layer manufactured stream

Blake's facts (binding):

1. **xAI / Grok Build offers no billing webhook, push stream, or public billing
   API** for subscription usage or credit grants. The **dashboard is the only
   surface**.
2. **Confluent does** document a Costs API
   (`GET https://api.confluent.cloud/billing/v1/costs`, daily aggregation, data
   can lag **up to 72 hours**, needs OrganizationAdmin or BillingAdmin) plus the
   **Metrics API** for near-real-time consumption (e.g. Flink CFU) as a spend
   *proxy*.

Therefore billing is a **manufactured stream** — the same edge pattern as the
DDOT GTFS-RT poller: poll/push at the edge, emit **events** into
`detroit.transit.ops.events`, and let gardeners consume events (never clocks or
dashboards).

Every `billing.*` / drift event MUST set `payload.sourcing` and
`payload.layer` where applicable.

---

## Layer map (push vs polled, staleness)

| Layer | Event type(s) | Delivery | Cadence | Worst-case staleness | Notes |
| --- | --- | --- | --- | --- | --- |
| **1 — Agent self-report** | `billing.grokbuild.cycle_usage` | **True push** (agent emits at cycle completion) | Per cycle | **Seconds** after cycle end (agent must remember to emit) | **Primary** finest-grained billing stream. Fields: `tokens_in`, `tokens_out`, `model`, `est_cost_usd`, `sourcing=self-reported`. Out of Confluent $400 envelope. |
| **2 — Grok Build dashboard snapshot** | `billing.grokbuild.usage_snapshot` | **Polled** (no API — dashboard only) | Tight cadence (minutes) **during build hours**; emit **only on change/delta**, never a fixed heartbeat | **Minutes to hours** depending on when a human/agent can read the dashboard into the snapshot input file; never better than "last successful dashboard read" | Captures `included_usage_pct`, `credit_grant_balance_usd`. `sourcing=snapshot`. **Not a stream pretending to be push.** |
| **3 — Confluent reconciliation** | `billing.confluent.spend_snapshot`; on material drift → `dataquality.billing_drift_detected` | **Polled** Costs API (daily actuals) + Metrics API (near-real-time proxy) | Daily Costs pull; Metrics on the same billing workflow run | Costs: **up to 72 h** (documented). Metrics proxy: **minutes**, but is **not** invoice-truth | Compare Layer 3 actuals/proxy against **sum of Layer 1** `est_cost_usd` (agent) and/or Confluent plan burn. Drift event carries both figures as evidence. |

**Do not pretend a polled source is a stream.** Cron/workflow schedules exist only to *poll and emit*; action is woken by the resulting events (GARDENING.md).

---

## Layer 1 — push (required every cycle)

Every cycle_usage event **must** include `cost_class` (`operating` | `build`) and preferably `role` (maps via STEERING.md).

```bash
python3 tools/ops_events/billing_layer1.py \
  --tokens-in 0 --tokens-out 0 --model "…" --est-cost-usd 0 \
  --role builder   # → cost_class=build; use gardener/verifier/submission for operating
```

Cycle completion (dispatcher or gardener) emits `agent.cycle.started`,
`agent.cycle.completed`, `billing.grokbuild.cycle_usage`, and `billing.runrate`
in one call. The dispatcher script calls the same function at the end of a
cycle when `BILLING_TOKENS_IN`, `BILLING_TOKENS_OUT`, and `BILLING_MODEL` are
set. Missing counts emit nothing (no zero-token heartbeat). The dispatcher
workflow file is not the emitter.

```bash
python3 tools/ops_events/billing_cycle.py complete \
  --caller dispatcher --role builder \
  --tokens-in 1200 --tokens-out 400 --model grok-4.7 --no-kafka

python3 tools/ops_events/billing_cycle.py complete \
  --caller gardener --role gardener \
  --tokens-in 200 --tokens-out 50 --model grok-4.7 --no-kafka
```

Fixture dry-run (no Kafka, no dashboard API):

```bash
python3 tools/ops_events/billing_dry_run.py \
  --fixture tools/ops_events/fixtures/billing-cycles.json \
  --proof tools/ops_events/fixtures/dry-run-proof.jsonl
```

Also mirror tokens in the PR **Token accounting** block and CYCLELOG columns.

---

## Layer 2 — dashboard snapshot (delta-only)

There is **no** Grok Build billing API. The snapshot emitter:

1. Runs on a tight schedule during build hours (`ops-events-billing.yml`).
2. Reads the latest dashboard figures from workflow inputs and/or
   `artifacts/ops-events/grokbuild-dashboard.json` (written by an agent/human
   who can see the dashboard).
3. Compares to the last emitted snapshot state
   (`artifacts/ops-events/grokbuild-snapshot-state.json`).
4. Emits `billing.grokbuild.usage_snapshot` **only if**
   `included_usage_pct` or `credit_grant_balance_usd` changed beyond epsilon.
5. If figures are missing → **no event** (silence ≠ heartbeat).

Helper: `python3 tools/ops_events/billing_layer2.py --from-file …`

---

## Layer 3 — Confluent Costs + Metrics reconcile

```
GET https://api.confluent.cloud/billing/v1/costs?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD
Authorization: Basic base64(cloud_api_key:cloud_api_secret)
```

- Requires OrganizationAdmin or BillingAdmin on the Cloud API key.
- Daily aggregation; **up to 72 h lag** — use a `start_date` at least 72 h prior
  when asking for "complete" days (Confluent guidance).
- Metrics API (telemetry) supplies near-real-time CFU/CKU-style consumption as a
  **proxy** (`sourcing=api`, `freshness=proxy`), never as final invoice truth.

On each reconcile run:

1. Emit `billing.confluent.spend_snapshot` with Costs totals (+ optional Metrics
   proxy fields). `sourcing=api` on success; on auth/404, **do not fabricate** —
   emit nothing for Costs and record a NOTICE (or a snapshot from BUDGET.md
   ledger with `sourcing=derived` only when explicitly requested).
2. Sum recent Layer 1 `est_cost_usd` from the local JSONL (agent cost — out of
   envelope) is **not** compared dollar-for-dollar to Confluent Costs.
   Material drift for **Confluent envelope** compares Costs/Metrics burn to
   BUDGET.md ledger / plan path. Material drift for **agent usage accounting**
   compares Layer 2 credit-grant/included-usage deltas to sum of Layer 1 when
   both are present.
3. If `|a - b| / max(|ref|, epsilon) >= DRIFT_THRESHOLD` (default **20%**,
   aligned with BUDGET variance), emit
   `dataquality.billing_drift_detected` with both figures in the payload.

Helper: `python3 tools/ops_events/billing_layer3.py`

---

## Run-rate layer (token-first, two cost classes, event-driven)

Burn is managed as a **run rate**, **token run rate first**, split by `cost_class` (STEERING.md / BUDGET.md).

| Event | When emitted | Delivery | Fields / meaning |
| --- | --- | --- | --- |
| `billing.runrate` | After **every** Layer 1 `cycle_usage` and **every** Layer 2 snapshot **delta** | Derived — **not** a heartbeat | Per-class + combined: `operating` / `build` / `combined` each with tokens_per_hour_*, usd_per_hour, reservoir_remaining_*; plus `operating_reserve_tokens`, `build_envelope_tokens`, safety factor **1.5**, `hours_to_deadline`, build `required_tokens_per_hour` / `variance_pct` |
| `billing.runrate_below_target` | Build `variance_pct < 0` for **two consecutive** runrates | Escalation / fleet | Launch more **build** agents (targets build envelope) |
| `billing.operating_overrun` | Operating tokens/hour > operating_reserve / hours_left | Alarm | Operating ahead of protected reserve trajectory |
| `billing.build_envelope_exhausted` | `build_envelope_tokens <= 0` | **Completion signal** (not an alarm) | Expected near deadline; operating reserve still covers Sunday verification/submission |

**Envelopes:** `operating_reserve = op_rate × hours_left × 1.5` (protected); `build_envelope = reservoir − operating_reserve` (fleet target to land at zero at deadline).

Helper: `python3 tools/ops_events/billing_runrate.py` (also invoked from `billing_layer1.py` / `billing_layer2.py`).

## Derived budget events (still billing.*)

| Event | Sourcing | Meaning |
| --- | --- | --- |
| `billing.budget.spent` | `derived` | Ledger / apply evidence charged a BUDGET.md plan line |
| `billing.budget.threshold_crossed` | `derived` | Cumulative Confluent burn ≥ **$320** (80% of $400) — wakes budget gardener + escalates |

---

## What we explicitly do **not** claim

- No Grok Build webhook or public billing API.
- No "real-time Confluent invoice stream" — Costs are daily and lag up to 72 h.
- Metrics ≠ bill.
- Polled Layer 2/3 are **not** push streams; they are edge pollers that mint events.
