# mesh.telemetry

Observability signals (traces, metrics, structured logs) as a Bitol data product.

| Artifact | Role |
| --- | --- |
| [`mesh.telemetry.odps.yaml`](mesh.telemetry.odps.yaml) | ODPS v1.1.0 product manifest |
| [`contracts/telemetry-signals.odcs.yaml`](contracts/telemetry-signals.odcs.yaml) | ODCS v3.2.0 contract for the unified envelope |

See [OBSERVABILITY.md](../../OBSERVABILITY.md) for emitters, the signal model, and backend env vars.

**TODO:** Align the event envelope with `data-products/build-events/` when that product exists on `main`.
