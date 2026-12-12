# MATURITY — data product readiness

Every data product in this repo has two axes: **lifecycle** (where it sits in its life) and **maturity** (how ready it is to be trusted and composed).

## Lifecycle axis (Bitol ODPS status)

ODPS `status` values, mapped to the six phases in Jean-Georges Perrin's *Building Data Products*:

| ODPS status | Lifecycle phase |
| --- | --- |
| `draft` | initiation; design & development |
| `active` | deployment & release; operations & maintenance; evolution & improvement |
| `deprecated` | evolution & improvement (sunset announced) |
| `retired` | retirement & decommissioning |

Declare status on the ODPS manifest. Do not jump past a phase the evidence does not support.

## Maturity axis (readiness levels)

| Level | Name | Meaning |
| --- | --- | --- |
| **M0** | Raw | Source connected; no ODPS manifest yet |
| **M1** | Described | ODPS manifest exists and validates against the Bitol schema |
| **M2** | Contracted | An ODCS contract on every output port, with schema and ownership, validating |
| **M3** | Verified live | Data flowing; data-quality rules in the ODCS; feed liveness green; lineage visible in Confluent Cloud |
| **M4** | Composable | SLA declared in the contract; another product may bind it as an input port |

Claim the level on the ODPS manifest via `customProperties`:

```yaml
customProperties:
  - property: maturity
    value: M1
```

Cycles promote **one level at a time**. Each promotion is logged in `CYCLELOG.md` with evidence.

## Promotion rule (composites)

A composite product, such as Detroit Opportunity Scan, may declare input ports only on products at M3 or higher.

## Gate enforcement

`tools/verify/check_odps_odcs.sh` runs two scripts. `tools/verify/check_odps_odcs.py` validates manifests against pinned Bitol schemas and checks port bindings. `.github/scripts/check_contracts.py` checks evidence for the claimed level.

- **M1.** The ODPS manifest validates against the pinned Bitol schema.
- **M2.** M1, plus an ODCS on every output port. The contract has `schema` and ownership (`team`).
- **M3.** M2, plus a data-quality section in the ODCS. Live flow, feed liveness, and Confluent lineage are cycle evidence in `CYCLELOG.md`. The script does not call Confluent.
- **M4.** M3, plus `slaProperties` on the ODCS.

An unevidenced claim fails the check. A pull request that raises a product's maturity level must pass the checks for that level. See [GATE.md](GATE.md).
