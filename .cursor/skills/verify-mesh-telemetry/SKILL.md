---
name: verify-mesh-telemetry
description: Prove mesh.telemetry data-product claims against live artifacts — ODPS/ODCS schema validation, emit.py JSONL envelopes, and no-op-without-collector behavior. Use before claiming the telemetry product works; committed YAML alone is not proof.
---

# Verify mesh.telemetry

An agent's claim that **`mesh.telemetry` works** must be backed by at least one **live check** from this skill: Bitol schema validation of the committed ODPS/ODCS, a real JSONL envelope written by `tools/telemetry/emit.py`, or the emitter unit tests against the envelope shape. **Editing the YAML or README alone does not count.**

This is the project-local verification skill for the `mesh.telemetry` data product (pstack `create-verification-skill` pattern). Feature recipes live in `features/`. Product docs: `data-products/telemetry/`, `OBSERVABILITY.md`.

## Launch

There is no long-lived app server. "Launch" means a usable verification context:

1. Repo root with `data-products/telemetry/mesh.telemetry.odps.yaml` and `data-products/telemetry/contracts/telemetry-signals.odcs.yaml`.
2. Python 3 available; for ODPS/ODCS checks, deps from `tools/verify/requirements.txt` (install if missing).
3. Optional network for Bitol schema download (`tools/verify/check_odps_odcs.sh`) and optional OTLP export.

Ready means: `tools/verify/check_odps_odcs.sh` can run (or report a clear dependency failure) **and** `python3 tools/telemetry/emit.py --help` exits 0. A process that merely exists is not ready.

Teardown never deletes Confluent resources or committed manifests.

## Doctor

Run first whenever anything looks off (read-only):

```bash
test -f data-products/telemetry/mesh.telemetry.odps.yaml
test -f data-products/telemetry/contracts/telemetry-signals.odcs.yaml
python3 tools/telemetry/emit.py --help >/dev/null
python3 -c "import yaml, jsonschema" 2>/dev/null || python3 -m pip install --user -q -r tools/verify/requirements.txt
```

Doctor fails if manifests are missing or `emit.py` cannot start. Do not drive a shared OTLP collector you did not intend to write to.

## Drive

Prefer the feature map under `features/`. Harnesses, in order of preference:

1. **ODPS/ODCS gate** — `tools/verify/check_odps_odcs.sh` (validates against Bitol published JSON Schemas).
2. **Emit JSONL** — `python3 tools/telemetry/emit.py` into an isolated log file under `artifacts/verify-mesh-telemetry/`.
3. **Unit tests** — `python3 -m unittest` in `tools/telemetry/` for envelope shape and no-endpoint no-op export.

Pair every product claim with an exact command and observable result. Save transcripts under `artifacts/verify-mesh-telemetry/<feature>/` (gitignored parent `artifacts/telemetry/` style — this path is listed in `.gitignore`).

## Evidence

Proof standards:

| Claim | Acceptable evidence | Not evidence |
| --- | --- | --- |
| Manifests are Bitol-valid | `check_odps_odcs.sh` PASS lines for both ODPS and ODCS files | YAML opens in an editor |
| Product publishes a span envelope | JSONL line with `event_type=trace.span`, `source=mesh.telemetry`, ids present | Code review of `emit.py` |
| No collector required | Emit exit 0 with `OTEL_EXPORTER_OTLP_ENDPOINT` unset; file still written | Comment in OBSERVABILITY.md |
| Envelope fields match contract intent | Emitted keys include `event_id`, `event_ts`, `event_type`, `source`, `trace_id`, `span_id` | Schema file exists |

Capture: command, exit code, stdout/stderr, and (for emit) the JSONL path with redacted secrets if any headers were set.

## Cleanup

- Remove local scratch only: temporary log files you created **outside** `artifacts/verify-mesh-telemetry/` if any.
- **Do not** delete proof under `artifacts/verify-mesh-telemetry/`.
- **Do not** delete `data-products/telemetry/` manifests.
- Never kill unrelated Python or collector processes by name.

## Helpers

```bash
# Schema gate (Bitol ODPS + ODCS)
tools/verify/check_odps_odcs.sh

# Emit one span to an isolated proof file (no OTLP)
unset OTEL_EXPORTER_OTLP_ENDPOINT
mkdir -p artifacts/verify-mesh-telemetry/emit-jsonl
python3 tools/telemetry/emit.py \
  --name verify-mesh-telemetry \
  --status PASS \
  --duration-ms 1 \
  --log-file artifacts/verify-mesh-telemetry/emit-jsonl/telemetry.jsonl

# Emitter unit tests
cd tools/telemetry && python3 -m unittest test_emit.py -v
```

## Rule (non-negotiable)

**Done ⇒ live check.** Before stating that `mesh.telemetry` works, run the matching feature recipe and cite its evidence. Manifest edits and green CI for unrelated paths are proxies — they do not satisfy `principle-prove-it-works` for this product.

See also: root `OBSERVABILITY.md`, `VERIFY.md`, skills `principle-prove-it-works`, `create-verification-skill`, `maintain-verification-skill`.
