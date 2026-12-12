# Dimension snapshots

Normalized JSON envelopes produced by `tools/dimensions/` loaders from City of
Detroit ArcGIS Feature Layers. Each file records `source_service_url` and
`retrieved_at` alongside `records`.

| File | Dimension | Notes |
| --- | --- | --- |
| `schools.json` | Primary and Secondary Schools | CEPI entity code in `entity_code` |
| `bus_stops.json` | DDOT Bus Stops | Point geometry as `lon` / `lat` |
| `parcels.json.gz` | Parcels (Current) | Centroid spine; gzip for size |

Re-run loaders to refresh (idempotent overwrite). Exact service URLs are pinned
in `DATA_SOURCES.md`.
