# mesh.telemetry

Observability signals (traces, metrics, structured logs) as a Bitol data product.

| Artifact | Role |
| --- | --- |
| [`mesh.telemetry.odps.yaml`](mesh.telemetry.odps.yaml) | ODPS v1.1.0 product manifest |
| [`contracts/telemetry-signals.odcs.yaml`](contracts/telemetry-signals.odcs.yaml) | ODCS v3.2.0 contract for the unified envelope |

See [OBSERVABILITY.md](../../OBSERVABILITY.md) for emitters, the signal model, and backend env vars.

**Prove it works:** use the project verification skill [`.cursor/skills/verify-mesh-telemetry/`](../../.cursor/skills/verify-mesh-telemetry/SKILL.md) (ODPS/ODCS gate, live JSONL emit, emitter unit tests). Committed YAML alone is not proof.

**Envelope alignment:** Ops control-plane events are
[`data-products/build-events/`](../build-events/) (`detroit.transit.ops.events`).
Shared id/time/source mapping is noted in [OBSERVABILITY.md](../../OBSERVABILITY.md).
