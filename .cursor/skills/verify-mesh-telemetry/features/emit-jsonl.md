# Emit JSONL envelope

Operators and agents can emit one mesh.telemetry signal as a JSON Lines envelope on disk without configuring a collector — proving the product's "no collector required" delivery path.

## Sub-features

- `emit-file` — `emit.py` appends one JSON object per invocation.
- `envelope-shape` — envelope carries `event_id`, `event_ts`, `event_type`, `source`, `trace_id`, `span_id`, `name`, `status`, `duration_ms`.
- `source-tag` — `source` is `mesh.telemetry`.

## How to get to it (user POV)

- From the repo root, run `python3 tools/telemetry/emit.py` with a log file path.
- Use the verify-gate path that calls `emit.py` after `tools/verify/run_all.sh` (see OBSERVABILITY.md).

## Driving it with emit

Preconditions:

- `python3 tools/telemetry/emit.py --help` works.
- `OTEL_EXPORTER_OTLP_ENDPOINT` is unset for this recipe.
- Target directory `artifacts/verify-mesh-telemetry/emit-jsonl/` exists or can be created.

- **Prepare proof dir.** Run `mkdir -p artifacts/verify-mesh-telemetry/emit-jsonl`.
- **Emit one span.** Run `unset OTEL_EXPORTER_OTLP_ENDPOINT` then `python3 tools/telemetry/emit.py --name verify-mesh-telemetry --status PASS --duration-ms 1 --log-file artifacts/verify-mesh-telemetry/emit-jsonl/telemetry.jsonl`. Exit code `0`.
- **Read the artifact.** Run `python3 -c "import json,pathlib; p=pathlib.Path('artifacts/verify-mesh-telemetry/emit-jsonl/telemetry.jsonl'); print(p.read_text())"` (or `tail -n 1` the file). The line parses as JSON.
- **Proof.** Assert `event_type` is `trace.span`, `source` is `mesh.telemetry`, and `trace_id` / `span_id` are non-empty. Keep the JSONL file as evidence.

## Gotchas

- Writing only to stdout is not this feature; the product's file-artifact path is the JSONL log file.
- If `OTEL_EXPORTER_OTLP_ENDPOINT` is set, export may attempt a network POST; unset it for the no-collector proof.
- Cleanup must not delete `artifacts/verify-mesh-telemetry/emit-jsonl/telemetry.jsonl` after a successful proof.
