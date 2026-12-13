# OBSERVABILITY — mesh telemetry

Observability for this mesh is **built by the mesh**: signals are a data product
([`data-products/telemetry/`](data-products/telemetry/mesh.telemetry.odps.yaml)),
emitted by ingest services and CI, and optionally shipped over standard
OpenTelemetry env vars. No collector is required for local runs or tests.

## What emits telemetry

| Emitter | Signals | How |
| --- | --- | --- |
| **Verify gate** (`.github/workflows/verify-gate.yml`) | Span: gate duration + PASS/FAIL; on `push` to main also build-events `pr.merged` / `revert.*` / budget `cycle.escalated` | `tools/telemetry/emit.py` after `tools/verify/run_all.sh`; `tools/reverts/emit_merge_events.py` + `check_budget_and_pause.py` (see [REVERTS.md](REVERTS.md)) |
| **`tools/telemetry/emit.py`** | One envelope + optional OTLP span | Appends JSON Lines; OTLP/HTTP when `OTEL_EXPORTER_OTLP_ENDPOINT` is set |
| **Open311 poller** (`ingest/open311/`) | Spans: `open311.poll_cycle`, `open311.http.get`; counters: `poll_cycles`, `records_emitted`; logs with `trace_id` / `span_id` | OpenTelemetry Python SDK |
| **DDOT GTFS-RT poller** (`ingest/ddot_gtfsrt/`) | Spans: `ddot.poll_cycle`, `ddot.poll_feed`, `ddot.http.get`; same counters; correlated logs | OpenTelemetry Python SDK |
| **Agent cycles** (convention) | Trace tree: cycle → agent run → gate checks → PR outcome; token fields on the agent-run span / CYCLELOG line | Documented in [CYCLELOG.md](CYCLELOG.md) / PR body; emit via `emit.py` or future agent hooks |

Product contract: ODPS `mesh.telemetry` + ODCS `telemetry-signals`
(`data-products/telemetry/`).

## Signal model

Aligned with OpenTelemetry’s three signals, carried in one **event envelope**
(see ODCS schema):

| Signal | `event_type` | Typical fields |
| --- | --- | --- |
| **Traces** | `trace.span` | `name`, `trace_id`, `span_id`, `parent_span_id`, `duration_ms`, `status` |
| **Metrics** | `metric.point` | `name`, `metric_value`, `metric_unit`, attrs (e.g. gate check, feed) |
| **Logs** | `log.record` | `body`, `severity`, `trace_id`, `span_id` |

**Cycle trace shape (intended):**

```
cycle
 └── agent_run          (+ tokens_in, tokens_out, model, est_cost_usd)
      ├── gate_checks   (+ pass/fail counts, duration)
      └── pr_outcome    (+ merge/auto-merge result)
```

**Budget metrics:** `budget_burn_usd` / `budget_remaining_usd` vs the plan in
[BUDGET.md](BUDGET.md) (Confluent envelope). Token `est_cost_usd` is **agent**
cost estimate — out of the $400 Confluent envelope (see BUDGET “not a separate
billable line”).

### Envelope alignment with ops / build-events

Operational control-plane events live in
[`data-products/build-events/`](data-products/build-events/) on topic
`detroit.transit.ops.events` (envelope: `event_id`, `type`, `family`,
`occurred_at`, `repo`, `actor`, `source`, `topic`, `payload`).

Telemetry (`mesh.telemetry`) remains the OTEL signal product (`event_id`,
`event_ts`, `event_type`, `source`, …). Map loosely:

| Telemetry field | Ops-events field |
| --- | --- |
| `event_id` | `event_id` |
| `event_ts` | `occurred_at` |
| `event_type` | `type` (namespaced families) |
| `source` | `source` |

Do not conflate OTEL spans with gardener wake events — gardeners consume
**ops-events**, not dashboards.

## Where signals go today

1. **Repo artifacts** — JSON Lines at `artifacts/telemetry/telemetry.jsonl`
   (gitignored locally; uploaded as the `mesh-telemetry` workflow artifact).
2. **Optional OTLP endpoint** — if `OTEL_EXPORTER_OTLP_ENDPOINT` is present
   (env or GitHub Actions secret), exporters send OTLP/HTTP. If unset,
   everything **no-ops** cleanly (file emit still works for `emit.py`; SDK
   tracers/meters are no-ops in pollers).

No secrets are required. No cloud spend is required for telemetry itself.

## Backend plug-in (env vars only — no new code)

Point any OTLP-compatible backend at the same variables the SDK and `emit.py`
already honor:

| Variable | Purpose |
| --- | --- |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Base URL (e.g. `http://localhost:4318` or your vendor HTTPS endpoint) |
| `OTEL_EXPORTER_OTLP_HEADERS` | Optional `key=value,key2=value2` (API keys for Grafana Cloud / Honeycomb) |
| `OTEL_SERVICE_NAME` | Service name (`verify-gate`, `ingest.open311`, …) |
| `OTEL_RESOURCE_ATTRIBUTES` | Optional resource tags (`deployment.environment=ci`, …) |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | Prefer `http/protobuf` for the Python SDK path |

**Examples (configure the collector/vendor; do not change this repo):**

- **Self-hosted OpenTelemetry Collector** — run Collector with OTLP HTTP receiver
  on `:4318`; set `OTEL_EXPORTER_OTLP_ENDPOINT=http://<collector-host>:4318`.
- **Grafana Cloud** — use the stack’s OTLP endpoint + instance auth header via
  `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_EXPORTER_OTLP_HEADERS`.
- **Honeycomb** — OTLP endpoint + `x-honeycomb-team=...` header the same way.

Traces → `/v1/traces`, metrics → `/v1/metrics`, logs → `/v1/logs` under that
base endpoint. Shipping new vendor SDKs or custom exporters is out of scope;
env vars only.

## Token accounting (CYCLELOG + PR bodies)

Additive fields for each agent run (do **not** rewrite historical CYCLELOG
rows). See [CYCLELOG.md](CYCLELOG.md) and [CYCLES.md](CYCLES.md):

| Field | Meaning |
| --- | --- |
| `tokens_in` | Prompt / input tokens |
| `tokens_out` | Completion / output tokens |
| `model` | Model id |
| `est_cost_usd` | Estimated USD for that run |

## Local smoke

```bash
# File-only emit (no collector)
python3 tools/telemetry/emit.py --name smoke --status PASS --duration-ms 1

# Ingest tests without a collector
python3 -m pip install -r ingest/open311/requirements.txt
python3 -m unittest discover -s ingest/open311/tests -v

cd ingest/ddot_gtfsrt && python3 -m pip install -r requirements-dev.txt && python3 -m pytest -q
```
