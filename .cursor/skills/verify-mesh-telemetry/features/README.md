# mesh.telemetry verification map

Maintained source for proving `mesh.telemetry` product claims. Read this index, then drive the matching feature file.

## Baseline preconditions

- Working tree includes `data-products/telemetry/mesh.telemetry.odps.yaml` and `contracts/telemetry-signals.odcs.yaml`.
- `python3` on `PATH`; install `tools/verify/requirements.txt` when ODPS/ODCS validation needs `yaml` / `jsonschema`.
- Prefer an isolated log file under `artifacts/verify-mesh-telemetry/<feature>/` so runs do not collide.
- Leave `OTEL_EXPORTER_OTLP_ENDPOINT` unset unless the feature explicitly tests OTLP export.
- Never treat "YAML committed" or "README updated" as proof. Never destroy cloud resources to reset a verify run.

## Driving conventions

- Start from doctor in `../SKILL.md` unless a feature says otherwise.
- Treat every command as literal; keep product ids, paths, and flag names unchanged.
- Record feature ID and harness (odps-odcs / emit / unittest) with every artifact.
- Redact `OTEL_EXPORTER_OTLP_HEADERS` from anything pasted into chat or PRs.

## Proof and skip reporting

- Capture the check and the resulting artifact, not only "exit 0".
- ODPS/ODCS proof includes PASS lines naming both manifest paths.
- Emit proof includes the JSONL file contents (at least one envelope).
- If network is required for Bitol schemas and fetch fails, report failure with the unmet precondition — do not mark the feature verified by eyeballing YAML alone.

## Feature entry contract

Each feature file: H1, one paragraph, then exactly four H2s — `Sub-features`, `How to get to it (user POV)`, `Driving it with <harness>`, `Gotchas`.

## Features

- [ODPS and ODCS schema validation](./odps-odcs.md) — Bitol schema gate for the product manifests.
- [Emit JSONL envelope](./emit-jsonl.md) — live file artifact from `emit.py` without a collector.
- [Emitter unit tests](./emitter-unit-tests.md) — envelope shape and no-endpoint behavior.
