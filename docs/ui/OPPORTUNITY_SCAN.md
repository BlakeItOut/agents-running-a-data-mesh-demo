# Run the Detroit Opportunity Scan

The scan is one local page. It reads live DDOT vehicle positions and the portal dimension snapshots already in this repo, then ranks school clusters.

## Start the page

From the repo root:

```bash
./ui/serve.sh
```

Open http://127.0.0.1:8080/.

The process loads `data/dimensions/` once, then refreshes vehicles from `https://www.myddotbus.com/gtfsrt/vehicles` about every 15 seconds. `Refresh vehicles` forces a new fetch.

You should see a Detroit outline, bus pins, school clusters, a current-state table, ranked cards with counts, and what-if levers. Open the Lineage button for the product graph. The trust line says **Provisional** while any input product is below M3.

## What the score is

For each open school, inside the walk radius:

```
score = land_bank_weight * land_bank_count
      + vacant_weight * vacant_count
      + transit_weight * transit_term
```

`served` transit term is `stop_count + 3 * vehicle_count`. `gap` is `20 / (1 + stop_count + 3 * vehicle_count)`.

Land-bank parcels are those whose tax status mentions the Land Bank. Other vacant parcels are property classes 202, 302, and 402 and are not also counted as land bank. Each card prints the arithmetic.

The prompt filters by school name, address, or ZIP. A question that names none of those keeps the citywide ranking and says so.

## Maturity

Proven vs provisional follows MATURITY.md. Only M3 and M4 may be presented as proven. A ranked card is proven only when all four inputs are at that level:

- `detroit.transit.enriched.vehicle_positions`
- `detroit.portal.schools`
- `detroit.portal.bus_stops`
- `detroit.portal.parcels`

Those products have no ODPS manifest on `main`, so they are M0 and every card is provisional. A manifest `customProperties.productKey` plus `maturity` changes the label. Setting maturity on the composite alone does not.

Vehicle positions are decoded from the public GTFS-RT feed and joined to `gtfs_routes.json` and `gtfs_stops.json` on `route_id` and `stop_id`, the same keys as `flink/sql/03_enrich_vehicle_positions.sql`. This process does not read the Kafka topic. The amber source line on the page says that in the same words. Schools, stops, and parcels come from the committed files under `data/dimensions/`. Opportunity ranks are computed in this process.

## Checks

```bash
python3 -m unittest ui.scan.test_scan
```

Snapshot JSON, without the browser:

```bash
python3 -c 'import json; from ui.serve import snapshot_from_query; snap=snapshot_from_query({}); print(snap["trust"]["headline"], len(snap["clusters"]), snap["sources"]["vehicles"]["count"], snap["clusters"][0]["name"], snap["clusters"][0]["score_breakdown"])'
```
