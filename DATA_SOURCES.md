# Detroit-centric data sources for a “prompt → data product” streaming demo

Research snapshot for scoping a Confluent (Kafka / Flink + Streaming Agents) application focused on **publicly available, Detroit-centric** data. Transportation is prioritized; education is secondary enrichment.

**Scope:** candidate inventory and evaluation only — no application code.  
**Researched:** 2026-12-11. Endpoints and licenses can change; re-verify before production use.

---

## Ranked shortlist (best for a live streaming demo)

| Rank | Source | Why it fits a live Confluent demo | Verdict |
| --- | ---: | --- | --- |
| 1 | **DDOT GTFS-Realtime** | City-of-Detroit buses; open protobuf vehicle/trip/alert feeds (verified HTTP 200, `application/x-google-protobuf`); no API key on GTFS-RT URLs; high entity volume; pairs with static GTFS for enrichment | **Native stream via poll** (true real-time) |
| 2 | **QLINE GTFS-Realtime** | Woodward streetcar; keyless public protobuf on S3; same GTFS-RT pattern as DDOT; small fleet but clean and reliable | **Native stream via poll** (true real-time) |
| 3 | **Improve Detroit / SeeClickFix Open311** | Continuous civic events (potholes, rodent, signs, etc.); JSON API with timestamps from “now”; no key; strong Detroit narrative alongside transit | **Pollable API** (near–real-time) |
| 4 | **MDOT RIDE (traffic events, work zones, DMS, truck parking)** | Freeway/incident/work-zone context around Detroit; documented as real-time (work-zone registry lists ~5-minute cadence); REST + streaming API in the platform design | **Pollable / streaming API** (true near–real-time; **registration required**) |
| 5 | **SMART GTFS-Realtime (Swiftly)** | Metro suburban bus coverage that complements DDOT; true GTFS-RT — but **API key + restrictive Swiftly license** (display in-app; no redistribution of Content) | **Native stream via poll** (true real-time; **friction / license**) |

**Demo wiring tip:** treat GTFS-RT as a high-frequency HTTP poller (e.g. every 10–30s) writing protobuf or decoded Avro/JSON into Kafka; use static GTFS and school directory datasets as slowly changing dimension (SCD) topics for Flink joins. Education sources below are almost all batch — use them as enrichment, not as the “live” spine.

---

## Genuinely real-time Detroit / metro sources

Flagged as **true real-time** (vehicle/event telemetry updated on the order of seconds to a few minutes), not daily open-data refreshes:

| Source | Cadence (practical) | Auth | Notes |
| --- | --- | --- | --- |
| **DDOT GTFS-RT** (vehicles, trips, alerts) | Seconds–low minutes; Transitland fetches successfully ~every minute | None on GTFS-RT URLs | Clever Devices BusTime also exposes a keyed JSON API at `myddotbus.com` |
| **QLINE GTFS-RT** | Seconds–low minutes; S3 objects refresh continuously (sample `Last-Modified` within seconds of fetch) | None | Public ETA Transit S3 feeds |
| **SMART GTFS-RT** (Swiftly) | Seconds–low minutes | `Authorization` header API key | License limits redistribution |
| **MDOT RIDE** | Near–real-time (registry: work zones ~5m; operators often poll ~15–30m) | MiLogin for Business + API endpoint key | Traffic events, work zones, DMS, truck parking |

**Not** genuine real-time (even if updated often): City of Detroit ArcGIS layers such as Police Serviced 911 Calls, Blight Violations, Improve Detroit **portal** mirrors — these are **pollable / daily** open-data republishes. Prefer SeeClickFix Open311 for live civic requests.

---

## Transportation

### 1. DDOT — static GTFS + GTFS-Realtime

| Field | Detail |
| --- | --- |
| **Contains** | Static: routes, trips, stops, stop times, calendars for Detroit Department of Transportation buses. Realtime: vehicle positions, trip updates (ETA/adherence), service alerts |
| **Format** | Static: GTFS ZIP (CSV tables). Realtime: **GTFS-RT protobuf** (`application/x-google-protobuf`). Optional: Clever Devices BusTime REST/XML-JSON with self-provisioned key |
| **Update cadence** | Static: schedule-season / as published (multi-month validity windows). Realtime: **true real-time** |
| **API key / registration** | GTFS-RT: **none** observed. BusTime JSON API: key self-provisioned at [myddotbus.com](https://www.myddotbus.com). Static ZIP on `detroitmi.gov` may be behind Cloudflare bot challenges (HTTP 403 from datacenter IPs); mirrors via Transitland / Mobility Database |
| **License / terms** | No clear open-data license posted on the feed itself. City of Detroit open-data disclaimer is AS-IS / DoIT Terms of Use. Confirm reuse with DDOT before commercial redistribution. GTFS community expectation is open schedule reuse; treat live AVL as agency-controlled |
| **Endpoints** | Static (canonical): `https://www.detroitmi.gov/Portals/0/docs/deptoftransportation/pdfs/ddot_gtfs.zip`. RT: `https://www.myddotbus.com/gtfsrt/vehicles`, `/gtfsrt/trips`, `/gtfsrt/alerts` |
| **Streaming-friendliness** | **Native stream (poll GTFS-RT)** — top demo pick |

### 2. SMART — static GTFS + GTFS-Realtime (Swiftly)

| Field | Detail |
| --- | --- |
| **Contains** | Suburban Mobility Authority for Regional Transit schedules (~45 routes, 5k+ stops) and live vehicle/trip/alert feeds for metro Detroit |
| **Format** | Static: GTFS ZIP. Realtime: GTFS-RT protobuf via Swiftly |
| **Update cadence** | Static: seasonal. Realtime: **true real-time** |
| **API key / registration** | Static: none (`https://apps1.smartbus.org/gtfs/smart_gtfs.zip`, verified). Realtime: **required** — request at [goswift.ly/realtime-api-key](https://goswift.ly/realtime-api-key); `Authorization` header |
| **License / terms** | [Swiftly API License](https://www.goswift.ly/api-license-agreement): display Content in your Application; **no selling/leasing/sharing/transfer of Content** to third parties; require end-user terms mirroring restrictions; rate limits apply. Poor fit for an open Kafka “data product” that redistributes telemetry |
| **Endpoints** | RT: `https://api.goswift.ly/real-time/detroit-smartbus/gtfs-rt-vehicle-positions`, `.../gtfs-rt-trip-updates`, `.../gtfs-rt-alerts/` (401 without key) |
| **Streaming-friendliness** | **Native stream (poll)** with **license/ops friction** — use for display-only demos if a key is granted |

### 3. QLINE (M-1 Rail) — static GTFS + GTFS-Realtime

| Field | Detail |
| --- | --- |
| **Contains** | Woodward Avenue streetcar stops, schedule, vehicle positions, trip updates, alerts |
| **Format** | Static: GTFS ZIP. Realtime: GTFS-RT protobuf on public S3 |
| **Update cadence** | Static: as published. Realtime: **true real-time** |
| **API key / registration** | **None** on the ETA Transit S3 feeds (verified). (A Swiftly-hosted alternate exists in some catalogs and would need a key — prefer the public S3 URLs.) |
| **License / terms** | Transitland notes for static feed: use without attribution / derived products allowed. Confirm with operator for commercial products |
| **Endpoints** | Static: `https://s3.amazonaws.com/etatransit.gtfs/qline.etaspot.net/gtfs.zip`. RT: `.../position_updates.pb`, `.../trip_updates.pb`, `.../alerts.pb` |
| **Streaming-friendliness** | **Native stream (poll)** — excellent secondary live feed |

### 4. MDOT — traffic, incidents, work zones (RIDE + Mi Drive)

| Field | Detail |
| --- | --- |
| **Contains** | MDOT Real-Time Data Exchange (**RIDE**): Dynamic Message Sign status, truck parking availability, work zone location information (WZDx-aligned), traffic events. **Mi Drive** web UI: construction, lane closures, speeds, cameras, incidents, snowplow/maintenance, truck parking (human-facing; not a documented public JSON API) |
| **Format** | RIDE: REST query API returning JSON/GeoJSON; platform also described with a **real-time streaming API** alongside REST. WZDx feed registered nationally |
| **Update cadence** | Marketed as **real-time**; USDOT WZDx registry lists Michigan work-zone update frequency **5m**; third-party monitors often poll ~15–30m |
| **API key / registration** | **Yes** — create **MiLogin for Business**, discover “MDOT Real-Time Data Exchange (MDOT RIDE)”, obtain API endpoint key. Contact: MDOT-ITS-Data@Michigan.gov. Example pattern (key required): `https://mdotridedata.state.mi.us/api/v1/organization/michigan_department_of_transportation/dataset/work_zone_information/query?limit=200&_format=json` |
| **License / terms** | State of Michigan / MDOT terms via MiLogin and RIDE portal; confirm commercial reuse when registering. Mi Drive has a public disclaimer for traveler information |
| **Streaming-friendliness** | **Pollable API** (and potentially **native streaming API** after onboarding) — best non-transit transport source; onboarding is the bottleneck |

### 5. City of Detroit Open Data Portal (`data.detroitmi.gov`) — frequently updating / transport-adjacent

Portal is **ArcGIS Hub** (not Socrata). Catalog/feeds: DCAT-US, RSS. Feature services support JSON / GeoJSON / PBF queries. Portal disclaimer: AS-IS; DoIT Terms of Use. Many layers declare **no explicit license** — check metadata per dataset before redistribution.

| Dataset | Contains | Format | Cadence | Auth | Streaming verdict |
| --- | --- | --- | --- | --- | --- |
| **Improve Detroit Issues** (portal + SeeClickFix) | Non-emergency 311-style requests (potholes, graffiti, signs, rodent, etc.); status and timestamps | ArcGIS FeatureServer + CSV; **Open311 JSON** `https://seeclickfix.com/open311/v2/507/requests.json` | Portal mirror: **daily**. Open311: **continuous / near–real-time** (live open requests observed same-day) | None for public read | **Pollable API** (prefer Open311 for streaming) |
| **Police Serviced 911 Calls** (+ yearly views) | DPD emergency calls for service since 2016-09-20; priority, times, nearest intersection (privacy-generalized) | ArcGIS FeatureServer, CSV, GeoJSON, etc. | **Daily / rolling republish** (layer edit timestamps move; not CAD live stream) | None | **Pollable API / batch** — not true RT |
| **Blight Violations (Blight Tickets)** | Property maintenance tickets, fines, dispositions, geocodes | ArcGIS FeatureServer; bulk CSV zip via city APIs | **Once daily** (publisher statement) | None | **Pollable / batch daily** |
| **DDOT Bus Stops / routes geometry** | Stop locations and related GIS | Feature services | Infrequent / when changed | None | **Batch / SCD** |
| **Traffic Volumes (AADT)** | Annual average daily traffic by segment/year | Feature service | **Annual / multi-year** | None | **Batch only** |
| **Right of Way Permits** | DPW ROW permits | Feature service | When issued / periodic refresh | None | **Pollable / batch** |

Also useful for demos but lower frequency: demolitions, DLBA sales, energy benchmarking (usage described as daily for city buildings).

---

## Education

Education sources are **not** live streams. Best role: dimension tables for “schools near this bus route / 311 cluster / incident.”

### 1. Detroit Public Schools Community District (DPSCD)

| Channel | Contains | Format | Cadence | Auth | License / terms | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| **Schools API** (`api2.detroitk12.org/schools`) | School directory: names, addresses, grades, bell times, contacts | Documented as REST JSON/CSV; **as of 2026-12-11 the path returned HTML docs only** (JSON not verified working) | “Updated as often as possible” | None stated | Informal public API; no license page found | **Pollable API (fragile)** — verify before depending |
| **Contracts API** | Vendor contracts (id, vendor, amount, description, dates) | JSON at `/contracts/all` (verified); per-id download | **Nightly at midnight** | None | Informal public API | **Pollable API (daily batch)** |
| **Geocode API** | Address → lat/lon | JSON query `?a=` | On demand | None | Informal | Utility, not a stream |
| **DPSCD Public GIS Hub** | School locations and related GIS (~100 schools) | ArcGIS Feature Layer / Hub | Periodic (metadata shows occasional updates) | None for public layers | Often “No License Provided” — request permission | **Batch / pollable GIS** |

### 2. Michigan CEPI / MI School Data

| Channel | Contains | Format | Cadence | Auth | License / terms | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| **MI School Data** (public) | Aggregate enrollment, assessment, grad/dropout, college readiness, etc. | Interactive reports / downloads — **no general public REST API** for arbitrary queries | Typically **annual / school-year** release cycles | Public browse: none. Secure reports: MiLogin + authorization | Public aggregates: free to use/publish with **citation**. Secure reports: FERPA-restricted; no commercial marketing use | **Batch only** |
| **EEM Public Data Sets** | Educational Entity Master directory (LEA/PSA schools, districts, contacts, entity codes) | CSV / Excel / XML download by entity type | Continuously maintained directory; downloads are **point-in-time extracts** | Public downloads: none | Cite CEPI; public confidence / citation policy | **Batch / pollable download** (good SCD for Michigan schools) |
| **K-12 Data Files** | Flat files for analysts | Bulk files via mischooldata.org | Annual / periodic | None for public files | Cite CEPI | **Batch only** |

### 3. NCES (CCD + EDGE) — and API-friendly mirrors

| Channel | Contains | Format | Cadence | Auth | License / terms | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| **CCD flat files** | National public school/LEA universe: directory, membership, teachers, lunch eligibility, etc. Filter to Michigan / Detroit LEAs | Bulk flat / SAS ZIP (large) | **Annual** school year | None | **U.S. public domain** (us-pd) | **Batch only** |
| **EDGE Open Data / ArcGIS REST** | Geocoded school points, district boundaries, admin attributes | ArcGIS REST / GeoServices API | **Annual** layers (e.g. SY 2024–25) | None for public services | Public domain | **Pollable API wrapping annual batch** |
| **Urban Institute Education Data Portal** (third party) | CCD (and other) via JSON API; filter `fips=26` for Michigan | JSON API + CSV downloads | Follows CCD release lag | None (rate limits) | **ODC-By 1.0** (attribute Urban + dataset) | **Pollable API for annual data** — convenient, not real-time |

---

## Comparison matrix

| Source | Domain | Format | Cadence | Key? | Reuse posture | Streaming verdict |
| --- | --- | --- | --- | --- | --- | --- |
| DDOT GTFS-RT | Transit | Protobuf | True RT | No | Confirm with agency | Native stream (poll) |
| QLINE GTFS-RT | Transit | Protobuf | True RT | No | Permissive static notes; confirm live | Native stream (poll) |
| SMART GTFS-RT | Transit | Protobuf | True RT | Yes (Swiftly) | Restrictive (no Content redistribution) | Native stream (poll) + license risk |
| DDOT/SMART/QLINE static GTFS | Transit | GTFS ZIP | Seasonal | No | Generally open schedules | Batch / SCD |
| MDOT RIDE | Roads / ITS | JSON/GeoJSON (+ streaming API) | Near RT (minutes) | Yes (MiLogin) | State terms on signup | Pollable / streaming API |
| Improve Detroit Open311 | Civic 311 | JSON | Near RT | No | SeeClickFix / city terms | Pollable API |
| Improve Detroit portal layer | Civic 311 | ArcGIS | Daily | No | City AS-IS / often undeclared | Pollable daily |
| DPD 911 calls | Public safety | ArcGIS / CSV | Daily republish | No | City AS-IS; privacy generalized | Pollable / not RT |
| Blight tickets | Code enforcement | ArcGIS / CSV | Daily | No | City AS-IS | Pollable daily |
| DPSCD contracts | Education ops | JSON | Nightly | No | Informal public API | Pollable daily |
| DPSCD schools / GIS | Education directory | JSON?/ArcGIS | Occasional | No | Informal / often no license | Batch / SCD |
| CEPI EEM | Education directory | CSV/XML | Point-in-time | No | Cite CEPI | Batch |
| MI School Data public | Education outcomes | Reports/files | Annual | No* | Cite; free to publish | Batch only |
| NCES CCD/EDGE | Education national | Bulk + ArcGIS | Annual | No | Public domain | Batch / annual poll |

\*Secure MI School Data reports require MiLogin and are out of scope for a public streaming product.

---

## Recommended architecture for this repo’s next phase

1. **Live spine:** DDOT + QLINE GTFS-RT → Kafka (optional SMART if licensed for display-only).  
2. **Context spine:** Improve Detroit Open311 → Kafka; optional MDOT RIDE after MiLogin.  
3. **Enrichment (SCD):** static GTFS, CEPI EEM / NCES EDGE school points, DPSCD GIS locations.  
4. **Avoid as “live” claims:** portal 911/blight/demolition layers, MI School Data outcomes, CCD membership files.

---

## Primary references

- Transitland DDOT RT: https://www.transit.land/data/feeds/f-dpsc-detroitdepartmentoftransportation~rt  
- Transitland SMART RT: https://www.transit.land/data/feeds/f-smart~mi~rt  
- Transitland QLINE RT: https://www.transit.land/data/feeds/f-qline~mi~rt  
- Swiftly API license: https://www.goswift.ly/api-license-agreement  
- MDOT ITS / RIDE: https://www.michigan.gov/mdot/travel/safety/efforts/its/its-data  
- USDOT WZDx feed registry (includes Michigan): https://data.transportation.gov/resource/69qe-yiui  
- Detroit Open Data: https://data.detroitmi.gov / disclaimer: https://data-detroitmi.hub.arcgis.com/pages/disclaimer  
- SeeClickFix Open311: https://seeclickfix.com/open311/v2/docs  
- DPSCD APIs: https://api2.detroitk12.org/  
- CEPI Get Data / EEM: https://www.michigan.gov/cepi/mischooldata/get-data , https://cepi.state.mi.us/eem/PublicDatasets.aspx  
- NCES CCD files: https://nces.ed.gov/ccd/files.asp  
- NCES EDGE APIs: https://data-nces.opendata.arcgis.com/pages/use-apis  
- Urban Education Data Portal: https://educationdata.urban.org/documentation/

---

## Portal dimension loader endpoints (pinned)

Exact ArcGIS Feature Layer URLs used by `tools/dimensions/` loaders (BACKLOG portal dimension loaders). Recorded 2026-12-12. Re-verify if portal layer IDs move ([RISK.md](RISK.md)).

| Dimension | Portal dataset | Feature Layer URL |
| --- | --- | --- |
| **Schools** (Detroit Educational Institutions / Primary and Secondary Schools; CEPI `ENTITY_CODE`) | [Primary and Secondary Schools](https://data.detroitmi.gov/datasets/detroitmi::primary-and-secondary-schools) | `https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services/Primary_and_Secondary_Schools/FeatureServer/0` |
| **DDOT bus stops** | [DDOT Bus Stops](https://data.detroitmi.gov/datasets/detroitmi::ddot-bus-stops) | `https://services2.arcgis.com/qvkbeam7Wirps6zC/ArcGIS/rest/services/DDOT_Bus_Stops/FeatureServer/0` |
| **Parcels** (current tax year spatial spine) | [Parcels (Current)](https://data.detroitmi.gov/datasets/detroitmi::parcels-current) | `https://services2.arcgis.com/qvkbeam7Wirps6zC/ArcGIS/rest/services/Parcels_Current/FeatureServer/0` |

Normalized JSON snapshots land under `data/dimensions/` (`schools.json`, `bus_stops.json`, `parcels.json.gz`) with `source_service_url` and `retrieved_at` in each envelope.

### Static GTFS dimension mirror (Flink enrichment)

| Dimension | Canonical producer | Mirror used by `tools/dimensions/load_gtfs_static.py` |
| --- | --- | --- |
| DDOT `routes.txt` / `stops.txt` | `https://www.detroitmi.gov/Portals/0/docs/deptoftransportation/pdfs/ddot_gtfs.zip` (often Cloudflare 403 from datacenters) | Mobility Database **mdb-464** latest: `https://storage.googleapis.com/storage/v1/b/mdb-latest/o/us-michigan-detroit-department-of-transportation-ddot-gtfs-464.zip?alt=media` |

Snapshots: `data/dimensions/gtfs_routes.json`, `data/dimensions/gtfs_stops.json`. Kafka compacted topics: `detroit.transit.dim.gtfs_routes`, `detroit.transit.dim.gtfs_stops`.
