# Mock data contracts (UI scaffold)

These JSON files drive the Detroit Opportunity Scan UI until Kafka / live sinks are wired.
Field names are stable contracts: **swap a mock file for a poller FileSink export without rewriting the UI**.

| File | Mirrors | Live replacement |
| --- | --- | --- |
| `vehicles.json` | `ingest/ddot_gtfsrt` → `normalize_vehicle_position` → `detroit.transit.raw.vehicle_positions` | FileSink / topic consume |
| `schools.json` | Portal ArcGIS Detroit Educational Institutions dim loader (BACKLOG #3; not landed yet) | FeatureServer query dump |
| `bus_stops.json` | Portal ArcGIS DDOT bus stops dim loader (BACKLOG #3; not landed yet) | FeatureServer query dump |
| `open311_requests.json` | `ingest/open311` → `normalize_request` (`lon` from API `long`) | FileSink JSONL |
| `demolitions.json` | City demolition-pipeline parcels | ArcGIS layer export |
| `corridors.json` | Opportunity Scan corridor / school-cluster board | Flink / agent composite |
| `opportunities.json` | Ranked agent cards + evidence | data-product / scan ranks |
| `lineage.json` | Stream Lineage / trust placeholder | Confluent Lineage export |

Every **file** includes top-level `"source": "mock"` so the UI can label non-live data. Open311 **records** keep poller field `source: "seeclickfix.open311"`.
