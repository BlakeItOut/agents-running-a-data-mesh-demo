# BUDGET — planned burn-down to zero

Pre-authorized envelope: `ENVELOPE_USD = 400` in [STEERING.md](STEERING.md). Valid through **Sun Dec 13, 2026 11:59 PM PST**.

**Opening balance:** the Confluent Cloud account's **$400 credit**. Spend is against that credit only. Any spend beyond the credit (charges to a payment method) is out of scope and escalates.

This file is the **spend plan**. Caps alone are not enough — every dollar is allocated below; actuals are logged against the plan; the path ends at zero.

**Footprint priced:** PR #33 Terraform scaffold — Confluent environment (Stream Governance was priced as **ESSENTIALS**; live package is **ADVANCED** as of 2026-12-13T14:36Z and cannot be downgraded without deleting the environment), **Standard** Kafka cluster (`SINGLE_ZONE`), Flink compute pool **`max_cfu = 5`**, AWS **`us-east-1`**, Detroit-transit topics. Competition work may also use **Streaming Agents** and/or **Lightning Tables** (not provisioned as separate Terraform resources in #33; billed when used).

**All dollar figures below are ESTIMATES** unless marked otherwise. Each priced line states its **basis**. After the first `terraform apply`, verify rates in the Confluent Cloud billing/pricing surface and amend this plan via PR if actual unit rates or burn are **>20%** off the estimate (see [Rate verification](#rate-verification)).

---

## Phases (build plan)

| Phase | Window (PST) | Work | Primary plan lines |
| --- | --- | --- | --- |
| **1. Standup** | Fri Dec 11 evening → Fri night | `terraform plan` → `apply`; env, Standard cluster, Flink pool, topics; CLI/MCP reconcile; rate check | A1–A3, V1 |
| **2. Ingest / jobs running** | Sat Dec 12 | GTFS-RT + ArcGIS dims + Open311 publish; Flink enrich joins; Streaming Agents start | A1–A2, B1–B2, C1–C2 |
| **3. Demo / submission** | Sun Dec 13 through 11:59 PM | Agent/Lightning Tables proof, UI against live streams, submission artifacts | A1–A2, B1–B3, D1 |
| **4. Teardown** | Immediately after submission | Destroy billable resources; ledger closes at **0** | T1 |

---

## Planned allocation (sums to $400)

No unallocated slush. Unplanned spend needs a **plan amendment PR** through the [VERIFY.md](VERIFY.md) gate before money moves.

Letter IDs **A / B / C / D** are the spend buckets referenced by standup / Flink / ingest / demo cycles; numeric suffixes are the priced sub-lines.

| Line | Planned USD | Kind | BACKLOG / cycle | Window (PST) | Estimate basis |
| --- | ---: | --- | --- | --- | --- |
| **A1.** Kafka Standard eCKU | 50 | **ESTIMATE** | #7 / C1 (enables #2–#6) | Fri eve → teardown | Public list **$0.75 / eCKU-hour** (Standard; AceMQ/Confluent pricing page check Dec 2026). Plan **~1 eCKU** for low GTFS-RT + four topics over **~54 cluster-hours** (Fri ~18:00 → Sun ~24:00) → ~$40.50; **$50** includes brief scale-up headroom. |
| **A2.** Kafka network + storage | 10 | **ESTIMATE** | #2–#4 / C2–C3 | Fri → teardown | Public list **~$0.035–$0.050 / GB** in/out, **~$0.08 / GB-month** storage (Standard). Expected volume ≪ 5 GB over the weekend → tiny actual; **$10** is priced headroom, not a forecast of 5 GB. |
| **A3.** Stream Governance | 20 | **ESTIMATE** | governance schemas | Fri → teardown | Live package is **ADVANCED** at about **$1 / hour** (console price). It was upgraded outside this plan on 2026-12-13T14:36Z. Downgrade deletes the environment, so the package stays. About **18 hours** from that read through submission is **~$18**. **$20** is that remainder, moved out of V1. Schema count stays inside the Advanced included count. Business metadata requires this package. |
| **B1.** Flink SQL enrich / join jobs | 45 | **ESTIMATE** | #5 / C4 | Sat → submission | CFU billed on **usage**, not pool size (pool itself **$0**). Docs example rate **$0.21 / CFU-hour** (~$0.0035 / CFU-minute); region multiplier may apply. Plan ~**2 CFU** average × **~36 h** (Sat noon → Sun submission) ≈ $15; **$45** covers multi-statement jobs and spikes toward `max_cfu = 5` (worst-case 5×36×$0.21 ≈ $37.80). |
| **B2.** Streaming Agents (CFU) | 80 | **CAPPED ALLOWANCE** | #5–#6 / C5 | Sat eve → submission | Agents run on Flink compute; **steady CFU draw is not responsibly forecastable** from public docs alone (workload-dependent). Allowance capped at the **per-action max ($80)** — do not open a single agent action above this without escalation. |
| **B3.** Lightning Tables (CCU + storage) | 40 | **CAPPED ALLOWANCE** | #5–#6 / C5–C6 | Sun demo window | Public list **$0.105 / CCU-hour** (+ **$0.029 / GB-month** materialized storage). Query/materialization pattern unknown until demo path is chosen → **capped allowance**, not a point estimate. Prefer burning B1/B2 first if Agent-only proof suffices. |
| **C1.** Ingest-phase Kafka / publish burn | 35 | **ESTIMATE** | #2–#4 / C2–C3 | Sat | Extra eCKU minutes, partition traffic, and consumer fan-out while pollers + dim loaders run Saturday. Basis: residual of A1/A2 math under heavier Sat write/read; kept separate so Sat checkpoints show ingest-attributable burn. |
| **C2.** Optional managed connectors | 25 | **CAPPED ALLOWANCE** | #2–#4 | Sat | **Not in #33 scaffold** (custom pollers expected). If a Confluent managed connector is introduced, task/throughput SKUs vary by connector — **cannot price responsibly** until chosen → **$25** capped allowance; amendment PR if a specific connector is selected. |
| **D1.** Demo / submission surge | 50 | **CAPPED ALLOWANCE** | #5–#6 / C5–C8 | Sun noon → submission | Concurrent UI, lineage screenshots, Agent/Lightning demos, interactive Flink. Unknown concurrency → allowance (still ≤ per-action cap per discrete action). |
| **V1.** Rate-verification buffer | 20 | **CAPPED ALLOWANCE** | #7 / C1 | Fri night (after first apply) | Was $40. **$20** moved to A3 on 2026-12-13 to fund the live Advanced package through submission. What remains still absorbs rate deltas. |
| **T1.** Teardown closeout | 25 | **CAPPED ALLOWANCE** | C8 → teardown | Post-submission | Keep billable resources only until submission evidence is captured, then **`terraform destroy`** (or equivalent) to return billable footprint to **zero**. Any unspent T1/V1/etc. is logged as underspend; final ledger remaining must be **0**. |
| **Total** | **400** | | | | |

**Sum check:** 50 + 10 + 20 + 45 + 80 + 40 + 35 + 25 + 50 + 20 + 25 = **400**.

### What is *not* a separate billable line

- Flink **compute pool** presence (max 5 CFU) — no base charge; spend is B1/B2 CFU usage.
- Schema Registry schema count under the package's included count — the hourly package price is A3. The live package is Advanced, not the original Essentials $0 assumption.
- Non-Confluent costs (Cursor agents, local compute, GitHub) — **out of envelope**; do not charge the $400 credit.

---

## Path to zero (planned remaining)

| Checkpoint (PST) | Planned remaining USD | Planned cumulative burn | Phase context |
| --- | ---: | ---: | --- |
| Opening (pre-apply) | 400 | 0 | Credit available |
| **Fri night** | 340 | 60 | Standup applied; A1 early hours + V1 reserved/partial; rate check done |
| **Sat noon** | 260 | 140 | Ingest publishing; Flink jobs starting (B1); C1 underway |
| **Sat night** | 150 | 250 | Ingest/jobs steady; Agents beginning (B2); Sat EOD remaining in the ~$100–150 band |
| **Sun noon** | 90 | 310 | Demo surge opening (D1); still **under** 80% envelope ($320) |
| **Submission** (≤ 11:59 PM Sun) | 25 | 375 | Form submitted; T1 held for teardown |
| **Post-submission teardown** | **0** | 400 | Billable resources destroyed; final ledger line closes at **literal zero** |

If actual cumulative burn at a checkpoint is **> 120% of planned cumulative burn** for that row → **escalate** with the variance explained (see Policy). Underspend → note in [CYCLELOG.md](CYCLELOG.md).

---

## Rate verification

**When:** Immediately after the first successful `terraform apply` (phase 1 / Fri night), before heavy Flink or Agent spend.

**Where:** Confluent Cloud Console → Billing / Cost / pricing for this environment (and public pricing page for the same SKUs).

**Check at least:**

1. Standard cluster **eCKU-hour** rate in **AWS us-east-1**
2. Kafka **ingress/egress** and **storage** rates
3. Flink **CFU-hour** (or CFU-minute) rate and any **regional multiplier**
4. Lightning Tables **CCU-hour** (if enabled)
5. That Stream Governance package is **Essentials** (not Advanced at $1/hour)

**Amend rule:** If any unit rate or early burn trajectory is **>20%** above the estimate basis used above, open a **plan amendment PR** updating this file (redistribute lines; keep total ≤ $400; restate path-to-zero) **before** continuing discretionary spend on B2/B3/D1. If rates are lower, note underspend risk in CYCLELOG and optionally amend to pull forward demo capacity — do not invent new untracked slush.

---

## Policy (short)

| Rule | Action |
| --- | --- |
| Eligible | Confluent Cloud for this project only; PR #33 scaffold defaults (Standard cluster, Flink pool ≤ 5 CFU, AWS us-east-1). Else escalate. |
| Credit only | Burn account credit. Payment-method charges → escalate. |
| On-plan only | Spend must charge a planned line above (or an amended plan merged via PR). |
| Value test | Must serve a critical-path [BACKLOG.md](BACKLOG.md) item (and the build-plan cycle that implements it). No speculative spend. |
| Per-action cap | > 20% of envelope (**$80**) → escalate, do not proceed. |
| Terraform | Always `plan` first; log plan as evidence; `apply` within policy needs no separate human approval. |
| Variance (over) | At a checkpoint, actual cumulative burn **> 120% of planned cumulative burn** → escalate with variance explained. |
| Variance (under) | Underspend vs plan at a checkpoint → note in [CYCLELOG.md](CYCLELOG.md) (usually a slipped step). |
| 80% burned (**$320**) | Escalate with a status summary; continue only if still authorized. Planned Sun-noon burn ($310) stays just under this; demo surge may cross it — escalate then as required. |
| 100% burned (**$400**) | Hard stop — no further spend; escalate. |
| End state | Teardown → remaining **0**; final ledger line closes the budget. |

---

## Run Rate (token-first — Grok Build / agent fleet)

Confluent $400 is the **cloud envelope** (ledger above). Separately, **agent token burn** is managed as a **run rate** so the fleet finishes the backlog before the deadline without idling while the **build envelope** remains ([STEERING.md](STEERING.md) fleet rule). Token accounting is split into two **cost classes**: `operating` and `build`.

**Deadline:** Sun Dec 13, 2026 11:59 PM PST.

**Events:** `billing.runrate` (on every Layer 1 `cycle_usage` and every Layer 2 snapshot **delta** — not a heartbeat); `billing.runrate_below_target` when **build** `variance_pct < 0` for **two consecutive** emissions → launch more agents; `billing.operating_overrun` when operating burn runs ahead of its reserve trajectory; `billing.build_envelope_exhausted` when the build envelope hits zero (**completion signal**, expected near deadline — not an alarm). Spec: [data-products/build-events/BILLING_SOURCES.md](data-products/build-events/BILLING_SOURCES.md).

### Two envelopes (token reservoir split)

Total Grok Build / credit **reservoir** is partitioned every `billing.runrate`:

| Envelope | Formula | Rule |
| --- | --- | --- |
| **OPERATING RESERVE** | `operating_tokens_per_hour × hours_to_deadline × safety_factor` (capped at total reservoir) | **Protected.** Build fleet may **not** consume it. Covers gardeners, verification/audit, events backbone, reconciliation, run-rate monitoring, and **Sunday submission-day work** (verification wave + submission assembly) — those are `cost_class: operating`. |
| **BUILD ENVELOPE** | `total_reservoir − operating_reserve` (≥ 0) | What the **fleet governor** targets so the reservoir lands at zero at the deadline rather than draining early. |

**Safety factor = 1.5×.** Justification: (1) Sunday verification + submission assembly is a bursty operating load that must still fit after feature work slows; (2) Layer 2 dashboard figures lag and understate remaining credit until a human/agent supplies them; (3) gardeners must stay funded if the build fleet is maxed. Amend via PR if measured operating rate is stable and lower.

### Reservoir estimate (assumptions — amend via PR)

| Assumption | Value | Notes |
| --- | ---: | --- |
| Blended USD per 1k tokens | **$0.02** | Converts credit-grant USD → token estimate (`BLENDED_USD_PER_1K_TOKENS`). **Estimate**, not a vendor invoice rate. |
| Tokens per USD | **50,000** | `1000 / 0.02` |
| Operating reserve safety factor | **1.5** | See above |
| Included allowance remaining | from Layer 2 `included_usage_pct` × total included allowance when known; else **0** until a dashboard snapshot supplies figures | Grok Build has **no** billing API — dashboard/snapshot only |
| Credit-grant balance | Layer 2 `credit_grant_balance_usd` | Same |
| `reservoir_remaining_tokens_est` (combined) | included remaining + (credit-grant USD × tokens/USD) | Updated on each `billing.runrate` |

### Submission day (Sunday) is operating

Verification wave and submission assembly on **Sun Dec 13** are **`cost_class: operating`** and **must** be covered by the operating reserve. Do not schedule that work against the build envelope.

### Target vs actual (budget gardener updates on each `billing.runrate`)

| Field | Target / formula | Latest actual | As-of |
| --- | --- | ---: | --- |
| `hours_to_deadline` | countdown to Sun Dec 13 11:59 PM PST | _(pending first runrate event)_ | — |
| `operating.tokens_per_hour_rolling_1h` | observe (feeds reserve) | _(pending)_ | — |
| `operating_reserve_tokens` | `op_rate × hours × 1.5` | _(pending)_ | — |
| `build_envelope_tokens` | `reservoir − operating_reserve` | _(pending)_ | — |
| `build.required_tokens_per_hour` | `build_envelope / hours_to_deadline` | _(pending)_ | — |
| `build.tokens_per_hour_rolling_1h` | ≥ build required (variance ≥ 0) | _(pending)_ | — |
| `combined.tokens_per_hour_*` | observe | _(pending)_ | — |
| `variance_pct` (build) | `(build_actual - build_required) / build_required` — keep ≥ 0 | _(pending)_ | — |

The **budget gardener** rewrites the "Latest actual" column on each `billing.runrate` event (event-driven; never a clock). Two consecutive negative **build** variances escalate via `billing.runrate_below_target`.

---

## Before / after every spend

1. **Before:** confirm the charge maps to a planned line; confirm phase window; read remaining balance; confirm the action is ≤ **$80**.
2. **After:** append one ledger row (`date`, backlog/cycle item, plan line, action, amount USD, remaining balance). Compare to the path-to-zero checkpoint when one is hit.

---

## Teardown (mandatory)

After submission evidence is captured (lineage screenshot, connector list, Flink query, schema):

1. Stop Streaming Agents / Flink statements / Lightning materializations (stops B1–B3 burn).
2. `terraform destroy` (or delete) the #33 footprint: connectors if any, topics, Flink pool, cluster, API keys, environment — until **no billable resources** remain for this project.
3. Append ledger rows for final burn and a closing row with **remaining = 0**.
4. If credit remains unused, record underspend in CYCLELOG; the **budget remaining** still closes at **0** (envelope consumed or released — plan complete, no further authorized project spend).

Staged 2026-12-14, not executed: [docs/teardown/README.md](docs/teardown/README.md). The destroy plan is logged from state serial 150, and [`.github/workflows/terraform-teardown.yml`](.github/workflows/terraform-teardown.yml) uploads a fresh `terraform plan -destroy` before any apply. Apply waits for `confirm=DESTROY`, `atlas=ATLAS`, and `submission_filed=FILED`. The ledger is not closed. Do not read the $398 arithmetic below as the credit balance. The rate draft is [docs/teardown/COST_ACCOUNTING.md](docs/teardown/COST_ACCOUNTING.md).

---

## Ledger

| date | backlog item | plan line | action | amount USD | remaining |
| --- | --- | --- | --- | ---: | ---: |
| 2026-12-12 | — | — | opening balance (account credit) | 0 | 400 |
| 2026-12-13 | Detroit runtime state assertions | B1 / A2 | Bounded SQL verification on the existing pool, then Kafka CEL fallback. Failed statements removed; no additional standing Flink work. | B1 ≤0.20 estimated at plan rate; A2 usage pending | pending actuals |
| 2026-12-13 | BACKLOG Streaming Agent | B2 | Statements running on `amazon.nova-micro` (1-minute route windows + alert rows). No Costs API amount yet. Stop with the three deletes in `flink/agents/README.md` if the statement is left up past the proof. | 0 | 400 |
| 2026-12-13 | D Lightning Table | B3 | Enable RTCE on `detroit.transit.enriched.vehicle_positions` (phase ACTIVE). Metered CCU; estimate ~1 CCU × ~18 h × $0.105 ≈ $2 through submission. Earlier A1/B1 cluster-hour actuals are still unlogged (open budget item). | 2 | 398 |
| 2026-12-13 | Stream Governance schemas | A3 | Reconcile declared package to live ADVANCED (already upgraded 2026-12-13T14:36Z; downgrade would delete the environment). Reallocated $20 from V1. No Costs API amount posted for the package hour yet. Schema registration itself is inside the included schema count. | 0 | 398 |
