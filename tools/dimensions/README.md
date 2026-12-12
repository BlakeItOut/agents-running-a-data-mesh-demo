# Portal dimension loaders

Small, idempotent Python loaders for City of Detroit ArcGIS Feature Layers.
Each script pulls a layer (pagination handled in `arcgis.py`) and writes a
normalized JSON snapshot under `data/dimensions/` with `source_service_url`
and `retrieved_at` recorded in the envelope.

## Run

```bash
cd tools/dimensions
python3 load_schools.py
python3 load_bus_stops.py
python3 load_parcels.py          # full current-tax-year spine (~380k rows → .json.gz)
# python3 load_parcels.py --limit 1000   # smoke test only
```

stdlib only — no extra pip packages.

## Outputs

| Script | Snapshot | Source layer |
| --- | --- | --- |
| `load_schools.py` | `data/dimensions/schools.json` | Primary and Secondary Schools (`ENTITY_CODE` = CEPI) |
| `load_bus_stops.py` | `data/dimensions/bus_stops.json` | DDOT Bus Stops |
| `load_parcels.py` | `data/dimensions/parcels.json.gz` | Parcels (Current) centroids |

Re-running a loader overwrites its snapshot path (idempotent refresh).
