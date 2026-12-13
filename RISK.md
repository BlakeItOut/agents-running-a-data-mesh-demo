# RISK — failure modes, gate checklist, escalation

Risk and gate plan for the Streamhouse Builders Day 2026 entry (deadline **Sun Dec 13, 2026 11:59 PM PST**). Grounded in [STEERING.md](STEERING.md), [VERIFY.md](VERIFY.md), [CYCLES.md](CYCLES.md), [BUDGET.md](BUDGET.md), [BACKLOG.md](BACKLOG.md), and [DATA_SOURCES.md](DATA_SOURCES.md).

North star order never changes under pressure: **Detroit Transit Live first**, **Detroit Opportunity Scan** only on top of a working Transit Live spine. SMART GTFS-RT stays **excluded** (key + restrictive Swiftly license).

---

## Failure modes

For each mode: how we detect it, what we do, what we cut.

### 1. DDOT GTFS-RT outage or format change

**Detect**

- Gate: `tools/verify/check_ddot_feeds.sh` — HTTP non-2xx (or unreachable) on `https://www.myddotbus.com/gtfsrt/vehicles`, `/trips`, `/alerts` ([VERIFY.md](VERIFY.md)).
- Runtime: poller decode errors; `Content-Type` no longer `application/x-google-protobuf`; zero entities for >2 consecutive poll intervals while HTTP still 200 (empty/stale feed).
- Static GTFS pull from `detroitmi.gov` returning Cloudflare **403** from datacenter IPs (known in [DATA_SOURCES.md](DATA_SOURCES.md)).

**Response / fallback**

1. Re-run the DDOT liveness check; note which of the three feeds failed.
2. Keep ingesting any DDOT feed that still returns protobuf; mark failed feeds degraded in the ODCS contract / product limitations — do not invent positions.
3. **Live spine fallback:** add **QLINE GTFS-RT** (keyless S3 protobuf — ranked #2 in [DATA_SOURCES.md](DATA_SOURCES.md)) so the map still moves if DDOT vehicles die.
4. **Static schedule fallback:** Transitland / Mobility Database mirrors for DDOT static GTFS when the city ZIP 403s. Do **not** open SMART GTFS-RT.
5. BusTime keyed JSON at `myddotbus.com` is display-only last resort — never the Kafka data-product spine (key + redistribution posture unclear).

**Cut**

- Opportunity Scan (anything that needs rich trip adherence or multi-agency join).
- Dual-agency “DDOT + SMART” framing in manifests (already wrong for this entry; SMART stays out).
- Alerts / trip-update enrichment if only `/vehicles` survives — ship vehicle positions alone and say so in the ODPS limitations.

### 2. ArcGIS portal layer changes (schools, bus stops, other dims)

**Detect**

- Dimension loaders (BACKLOG #3) return HTTP errors, empty FeatureServer pages, renamed fields, or moved layer IDs against the URLs recorded in [DATA_SOURCES.md](DATA_SOURCES.md).
- Enriched topic lag: `detroit.transit.enriched.vehicle_positions` stops joining schools/stops while raw positions still flow.
- Portal “Improve Detroit” mirror stale/broken while Open311 still works (prefer Open311 for civic — [DATA_SOURCES.md](DATA_SOURCES.md)).

**Response / fallback**

| Layer intent | Preferred | Fallback |
| --- | --- | --- |
| Schools enrichment | Detroit Educational Institutions (portal ArcGIS) | CEPI EEM extract or NCES EDGE points (batch SCD) |
| DDOT bus stops | Portal DDOT stops layer | Static GTFS `stops.txt` (Transitland mirror if city ZIP fails) |
| Civic / 311 | SeeClickFix Open311 agency **507** (keyless) | Do **not** treat the daily ArcGIS Improve Detroit mirror as live |

Pin layer IDs and field lists in the loader config; on schema drift, fail the unit and open a contract bump — do not silently remap.

**Cut**

- Schools overlay on Transit Live (product still ships on GTFS stops + live vehicles).
- Opportunity Scan inputs that depend on demolitions / land-bank / other portal layers not yet verified as keyless live feeds.
- Any claim that portal 911/blight layers are “real-time.”

### 3. Flink / Streaming Agents quota or model issues

**Detect**

- Flink compute pool at scaffold max (**5 CFU**, PR #33 / [STEERING.md](STEERING.md)); job fail/restart loops; CFU throttle in Confluent UI/CLI/MCP read-back.
- Streaming Agent tool/model errors, empty agent outputs, or agent statements that do not match topic contents (declared ↔ actual — [STEERING.md](STEERING.md)).
- Terraform plan that would raise `flink_max_cfu` above 5 → out of scaffold → escalate (do not apply).

**Response / fallback**

1. Keep `max_cfu = 5`. Never raise the pool to buy out of a bug.
2. Simplify Flink: Transit Live join path only (raw positions → enriched + stops/schools SCD). Pause Opportunity Scan jobs first.
3. Prefer one Streaming Agent (or Lightning Table path) that materializes the Transit Live contract over multiple concurrent agents.
4. If the agent model path is broken: ship the Flink SQL + ODPS/ODCS + live topics without the agent loop, and paste that Flink query into the submission form.

**Cut**

- Opportunity Scan ranking / what-if Flink.
- Extra Streaming Agents beyond the one required for the product claim.
- Heavy windowed aggregations that burn CFU without serving a submission artifact (lineage screenshot, pasted query, schema).

### 4. Credit burn overrunning the plan

**Detect**

- [BUDGET.md](BUDGET.md) ledger vs path-to-zero checkpoints (Fri EOD remaining **280**, Sat EOD **100**, Sun pre-submission **20**).
- Actual cumulative burn **> 120%** of planned cumulative at a checkpoint (>20% variance).
- Envelope **80%** burned (**$320**) or **100%** (**$400**).
- Any charge that would hit a payment method instead of the **$400 account credit**.
- Single action **> $80** (20% per-action cap).

**Response / fallback**

1. Stop the spend that triggered the rule; append the ledger row; escalate with variance explained ([CYCLES.md](CYCLES.md)).
2. Burn-down order when forced to shed cost: pause Flink pool (plan line B) → cut demo-phase extras (line D) → reduce ingest cadence / pause non-spine pollers (line C) → keep cluster baseline (line A) only as long as needed for submission evidence → post-submission teardown to **literal zero**.
3. No plan-amendment PR that *increases* the envelope. Amendments only reallocate within $400.

**Cut**

- Opportunity Scan entirely if still unbuilt when variance trips.
- UI beyond the one-screen scaffold (BACKLOG #6 can stay mock).
- Longer topic retention / extra partitions / second regions (scaffold is AWS us-east-1 only).

### 5. Agent cycles looping without progress

**Detect**

- Same [BACKLOG.md](BACKLOG.md) item fails the [VERIFY.md](VERIFY.md) gate **twice** ([CYCLES.md](CYCLES.md)).
- [CYCLELOG.md](CYCLELOG.md) shows the same unit repeatedly without a merge.
- Top unblocked item unchanged across two merged PRs that were supposed to clear it.
- Fixer PR churn: same check FAIL with the same root cause string.

**Response / fallback**

1. Stop cycling that item. Escalate once with: backlog id, both FAIL logs, last PR URLs, proposed cut or alternate path.
2. If another unblocked item exists on the critical path to Transit Live, start that cycle — do not idle the loop waiting on Blake for non-blocking work.
3. If the stuck item *is* the critical path (e.g. DDOT poller), switch to the documented fallback in this file (QLINE / static mirrors) as a **new** backlog unit, not a third silent retry.

**Cut**

- Non-spine backlog (Open311, Opportunity Scan, UI polish) until Transit Live contracts + live ingest pass the gate.
- “Nice” refactors and speculative Terraform outside the planned lines.

### 6. Sunday deadline compressing scope

**Detect**

- Clock: less than one full work cycle remains before **Sun Dec 13, 2026 11:59 PM PST** and Detroit Transit Live is not yet gate-green with live DDOT (or QLINE fallback) in Kafka.
- Budget underspend at Fri/Sat checkpoint noted in [CYCLELOG.md](CYCLELOG.md) (usually a slipped step — [BUDGET.md](BUDGET.md)).
- Submission artifacts still missing: public repo link, Stream Lineage screenshot, connector list, pasted Flink query, pasted schema. Business-problem paragraph still empty (**Blake only** — AI use there is disqualifying).

**Response / fallback**

1. **Freeze scope to Detroit Transit Live.** Opportunity Scan becomes a README “next” note, not a build target.
2. Minimum ship set:
   - ODPS + ODCS for Transit Live with **real** DDOT (or documented QLINE fallback) URLs — no placeholders ([BACKLOG.md](BACKLOG.md) #5).
   - Live poller → raw topic → one Flink (or Streaming Agent / Lightning Table) enrichment.
   - Gate green: ODPS/ODCS + terraform validate + DDOT (or updated feed check for the fallback in use).
   - Submission paste targets filled from the real cluster.
3. Blake writes the business-problem paragraph. Agents do not draft it “for review.”

**Cut (hard, in this order)**

1. Detroit Opportunity Scan (composite, ranking, what-if).
2. Open311 / schools / demolitions / land-bank if not already green.
3. UI beyond one screen; any mock that pretends to be live — label mock explicitly or drop it.
4. QLINE dual-feed polish if DDOT alone is enough for the lineage screenshot.
5. Anything that is not on the path to contracts + live spine + submission fields.

---

## Per-cycle gate checklist

Run in this order on every cycle unit. Record each as `PASS` / `FAIL` / `SKIP` (with reason) in the PR description ([VERIFY.md](VERIFY.md)).

1. **Backlog pick** — Top **unblocked** [BACKLOG.md](BACKLOG.md) item; skip **HUMAN** items (Blake merges #32–#35; Blake alone writes the business-problem paragraph).
2. **Budget pre-check** — If the unit will spend: map to a [BUDGET.md](BUDGET.md) plan line; remaining balance; ≤ $80 per action; credit only; scaffold defaults (Standard cluster, Flink ≤ 5 CFU, AWS us-east-1). Else no spend this cycle.
3. **Contracts first** — If the unit adds or changes `*.odps.yaml` / `*.odcs.yaml`: `tools/verify/check_odps_odcs.sh` must **PASS** (Bitol ODPS v1.1.0 / ODCS). No placeholders for feed URLs on Transit Live manifests headed to merge.
4. **Terraform** — If the unit touches `.tf`: `tools/verify/check_terraform.sh` (**PASS**). Before apply: `terraform plan` logged as evidence; apply only if still on-plan ([CYCLES.md](CYCLES.md)).
5. **Feed liveness** — `tools/verify/check_ddot_feeds.sh` (**PASS**) on every PR once ingest exists. If operating on QLINE fallback after a DDOT outage, say so in the PR and show the QLINE HTTP/protobuf check you ran instead of claiming DDOT PASS.
6. **Declared ↔ actual** — After any apply or connector/agent change: Confluent CLI or MCP read-back matches Terraform/ODPS claims (topics, pool CFU, connectors). Mismatch = **FAIL**, not a soft warning.
7. **Smallest unit + no self-merge** — One PR per unit; builder does not merge it. Full gate green → auto-merge; then update [BACKLOG.md](BACKLOG.md) and append [CYCLELOG.md](CYCLELOG.md).
8. **Secrets** — No keys, credentials, or `.env` contents in the tree or PR body (**FAIL** if present).
9. **Submission readiness (Sun / final cycles only)** — Confirm the five form artifacts are producible from what just merged: public repo URL, Stream Lineage screenshot target, connector list, one Flink query, one schema. Leave the business-problem paragraph to Blake.

Convenience runner for checks 3–5 as applicable:

```bash
tools/verify/run_all.sh
```

---

## Escalation rules

### What stops a cycle

- Same backlog item fails the verification gate **twice**.
- Envelope at **100%** ($400 burned) — no further spend.
- Proposed spend outside scaffold defaults, outside a planned [BUDGET.md](BUDGET.md) line, onto a payment method, or **> $80** in one action.
- Rolling 7-day revert rate **> 1%** — emit `cycle.escalated` / `github.merge.paused` and pause auto-merge in the same cycle ([REVERTS.md](REVERTS.md), [STEERING.md](STEERING.md#merge-autonomy)).
- Irreversible action with no Blake go-ahead (e.g. destroying an environment still needed for submission evidence before artifacts are captured).
- Attempt to write or AI-draft the competition **business-problem** paragraph.

Stopped cycles escalate; they do not retry silently.

### What wakes Blake

- Two gate failures on one backlog item, with both FAIL logs and PR links.
- Budget: **80%** burned ($320) status summary; **100%** hard stop; **>20%** over-plan variance at a checkpoint; any payment-method charge; any >$80 action request.
- **Revert-rate budget:** rolling 7-day revert rate **> 1%** ([STEERING.md](STEERING.md) / [REVERTS.md](REVERTS.md)) — same-cycle `github.merge.paused` + `agent.cycle.escalated` and auto-merge paused immediately (no dashboard wait) until the rate recovers or Blake re-authorizes with `auto-merge-reauthorized`.
- Out-of-scaffold Confluent changes (region, CFU > 5, non-project spend).
- Judgment calls no contract can settle — including the business-problem narrative (Blake writes it).
- Irreversible teardown or credential/account actions that are not already authorized by the budget teardown path after submission.
- Ignition: merges of PRs **#32–#35** (and this risk plan once open) when they still need a human merge.
- Automated revert skipped because the push range had **no** recognizable PR landing (attribution none — see [REVERTS.md](REVERTS.md)).

### What never wakes Blake

- Green-gate auto-merges and the next backlog spawn.
- On-plan `terraform plan` / `apply` inside the envelope and per-action cap.
- Status reports, progress narrations, or asking permission for work the gate and budget already authorize ([STEERING.md](STEERING.md)).
- Underspend vs plan at a checkpoint — note it in [CYCLELOG.md](CYCLELOG.md) only.
- `SKIP` on ODPS/ODCS when no manifests exist yet, or `SKIP` on Terraform when no `.tf` changed — with the reason stated.
- Routine fixer work on the **first** gate failure of an item.
- Choosing documented fallbacks in this file (QLINE, GTFS mirrors, CEPI/NCES schools, Open311 over portal 311) when detection criteria above are met and the unit still passes the gate.

---

## References

| Doc | Role |
| --- | --- |
| [STEERING.md](STEERING.md) | Mission, product order, envelope, principles |
| [VERIFY.md](VERIFY.md) | ODPS/ODCS, terraform validate, DDOT liveness |
| [CYCLES.md](CYCLES.md) | Event-driven loop, two-strike escalate |
| [BUDGET.md](BUDGET.md) | $400 plan, path to zero, variance rules |
| [REVERTS.md](REVERTS.md) | Revert-rate metrics, ledger, auto-revert limits |
| [BACKLOG.md](BACKLOG.md) | Ordered work; HUMAN ignition merges |
| [DATA_SOURCES.md](DATA_SOURCES.md) | DDOT / QLINE / Open311 / ArcGIS / SMART exclusion |
