# ODPS and ODCS schema validation

Consumers and agents trust that `mesh.telemetry` is a Bitol-conformant data product: the ODPS manifest and bound ODCS contract validate against the published JSON Schemas.

## Sub-features

- `odps-valid` — `mesh.telemetry.odps.yaml` validates as ODPS v1.1.0.
- `odcs-valid` — `telemetry-signals.odcs.yaml` validates as ODCS v3.2.0.
- `gate-script` — `tools/verify/check_odps_odcs.sh` is the repeatable entry point.

## How to get to it (user POV)

- Run the repo verify gate (`tools/verify/run_all.sh` or `tools/verify/check_odps_odcs.sh`).
- Open the product folder `data-products/telemetry/` and ask an agent to prove the manifests.

## Driving it with odps-odcs

Preconditions:

- Repo root; manifests present at the paths above.
- Network available to fetch Bitol schemas (or schemas already cached by a prior run).
- `yaml` and `jsonschema` importable after `tools/verify/requirements.txt` install.

- **Run the gate.** Execute `tools/verify/check_odps_odcs.sh`. Exit code `0`.
- **Confirm ODPS.** Stdout contains `PASS ODPS: .../mesh.telemetry.odps.yaml`.
- **Confirm ODCS.** Stdout contains `PASS ODCS: .../telemetry-signals.odcs.yaml`.
- **Proof.** Save stdout under `artifacts/verify-mesh-telemetry/odps-odcs/check.out`. The file shows both PASS lines and a final `PASS: ODPS/ODCS manifests valid against Bitol schemas`.

## Gotchas

- `SKIP: no *.odps.yaml` means you are on a tree without the product — that is not a pass for mesh.telemetry.
- A single PASS for one file is incomplete; both ODPS and ODCS must pass.
- Offline environments fail at schema download; report the fetch error rather than claiming manual YAML review.
