# Emitter unit tests

The emitter's envelope builder and file append path are covered by stdlib unit tests so agents can re-prove shape and no-endpoint behavior without a collector.

## Sub-features

- `unittest-envelope` — `build_envelope` defaults match the contract's correlation fields.
- `unittest-jsonl` — `append_jsonl` writes one object per line.
- `unittest-main` — `main` exits 0 and writes a file when no OTLP endpoint is set.

## How to get to it (user POV)

- Run `python3 -m unittest test_emit.py` from `tools/telemetry/`.
- Ask an agent to prove emit behavior without standing up OpenTelemetry Collector.

## Driving it with unittest

Preconditions:

- Working directory can import `emit` from `tools/telemetry/` (run tests from that directory).
- No external collector required.

- **Run tests.** Execute `cd tools/telemetry && python3 -m unittest test_emit.py -v`. Exit code `0`.
- **Proof.** Save stdout under `artifacts/verify-mesh-telemetry/emitter-unit-tests/unittest.out`. Output shows `OK` and passing tests including envelope defaults and file-only main.

## Gotchas

- Running from repo root without adjusting `PYTHONPATH` / cwd may fail to import `emit`; use `cd tools/telemetry` as documented.
- These tests do not replace the ODPS/ODCS gate or a live JSONL emit proof for product claims about committed manifests.
