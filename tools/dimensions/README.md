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
python3 load_gtfs_static.py      # DDOT routes.txt + stops.txt (MDB mdb-464 mirror)
python3 publish_gtfs_dims.py --dry-run
python3 publish_route_stop_cells.py --dry-run --score-feed
# python3 publish_gtfs_dims.py         # needs Kafka creds → dim topics
# python3 publish_route_stop_cells.py  # needs Kafka creds → route-stop cells
```

Portal loaders are stdlib only. GTFS static loader is also stdlib.
`publish_gtfs_dims.py` needs `confluent-kafka` (same as the DDOT poller).

## Outputs

| Script | Snapshot | Source layer |
| --- | --- | --- |
| `load_schools.py` | `data/dimensions/schools.json` | Primary and Secondary Schools (`ENTITY_CODE` = CEPI) |
| `load_bus_stops.py` | `data/dimensions/bus_stops.json` | DDOT Bus Stops |
| `load_parcels.py` | `data/dimensions/parcels.json.gz` | Parcels (Current) centroids |
| `load_gtfs_static.py` | `gtfs_routes.json`, `gtfs_stops.json` | DDOT static GTFS (Mobility Database mdb-464) |

Re-running a loader overwrites its snapshot path (idempotent refresh).
