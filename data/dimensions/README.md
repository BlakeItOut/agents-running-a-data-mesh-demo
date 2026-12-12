# Dimension snapshots

Normalized JSON envelopes produced by `tools/dimensions/` loaders from City of
Detroit ArcGIS Feature Layers. Each file records `source_service_url` and
`retrieved_at` alongside `records`.

| File | Dimension | Notes |
| --- | --- | --- |
| `schools.json` | Primary and Secondary Schools | CEPI entity code in `entity_code` |
| `bus_stops.json` | DDOT Bus Stops | Point geometry as `lon` / `lat` |
| `parcels.json.gz` | Parcels (Current) | Centroid spine; gzip for size |
| `gtfs_routes.json` | DDOT static GTFS `routes.txt` | Join key `route_id` (GTFS-RT) |
| `gtfs_stops.json` | DDOT static GTFS `stops.txt` | Join key `stop_id` (GTFS-RT) |

Re-run loaders to refresh (idempotent overwrite). Exact service URLs are pinned
in `DATA_SOURCES.md`. GTFS snapshots prefer the Mobility Database mdb-464 mirror
when `detroitmi.gov` returns Cloudflare 403.
