# Mock data contracts (UI scaffold)

These JSON files drive the Detroit Opportunity Scan UI until Kafka / pollers land.
Field names are stable contracts: **swap a mock file for a live export without rewriting the UI**.

| File | Mirrors | Live replacement |
| --- | --- | --- |
| `vehicles.json` | DDOT GTFS-RT poller decode → `detroit.transit.raw.vehicle_positions` | Topic consume / export |
| `schools.json` | Portal ArcGIS Detroit Educational Institutions dim loader | FeatureServer query dump |
| `bus_stops.json` | Portal ArcGIS DDOT bus stops dim loader | FeatureServer query dump |
| `open311_requests.json` | SeeClickFix Open311 `.../v2/507/requests.json` | Poller dump (same field names) |
| `demolitions.json` | City demolition-pipeline parcels | ArcGIS layer export |
| `corridors.json` | Opportunity Scan corridor / school-cluster board | Flink / agent composite |
| `opportunities.json` | Ranked agent cards + evidence | `detroit.transit.data_products` / scan ranks |
| `lineage.json` | Stream Lineage / trust placeholder | Confluent Lineage screenshot source |

Every file includes `"source": "mock"` so the UI can label non-live data.
