# DATA_VERIFICATION — independent data-layer audit

**When:** 2026-12-12T15:27Z–15:37Z (UTC)  
**Scope:** Re-pull live sources; re-query portal layers; locally re-validate Bitol ODPS/ODCS; audit PR #52’s “38 records” claim.  
**Constraints honored:** No pipeline / workflow / Terraform / poller / loader code changes in this PR — documentation only.

Verdicts: **PASS** | **PASS-WITH-NOTES** | **FAIL** | **UNPROVEN**.

---

## Summary

| # | Check | Verdict |
| --- | --- | --- |
| 1 | Live DDOT GTFS-RT vehicles vs poller (PR #42) + ODCS | **PASS-WITH-NOTES** (shape/freshness match poller; **no ODCS exists**) |
| 2 | City of Detroit portal layers vs dimension loaders (PR #50) | **PASS** (counts + key fields match; schools especially) |
| 3 | Every ODPS/ODCS vs official Bitol JSON Schemas (strict, local) | **PASS** (0 validation errors on 2 files) |
| 4 | PR #52 claim: 38 records on `detroit.transit.raw.vehicle_positions` | **UNPROVEN** by Actions; **partially corroborated** by agent-VM watermark only |

Mismatches → [BACKLOG.md](BACKLOG.md) items **17–19**.

---

## 1. DDOT GTFS-Realtime vehicle positions (vs PR #42)

### Method

- `GET https://www.myddotbus.com/gtfsrt/vehicles` (HTTP 200, `application/x-google-protobuf`, 7383 bytes) at **2026-12-12T15:27:33Z**.
- Decoded with `gtfs-realtime-bindings`; re-normalized with the repo poller (`decode_feed_message` + `iter_normalized_records`).
- Compared to PR #42 claims (README topic map, normalize shape, live smoke `entities=124`) and to any ODCS for vehicle positions.

### Live feed evidence

| Metric | Observed |
| --- | --- |
| HTTP status / content-type | 200 / `application/x-google-protobuf` |
| `header.gtfs_realtime_version` | `2.0` |
| `header.timestamp` | `1797089251` → `2026-12-12T15:27:31Z` |
| Feed age at pull | **3 seconds** |
| Entity / vehicle counts | **123 / 123** |
| Field presence (vehicles) | `vehicle`/`position`/`timestamp`/`bearing`/`speed`/`vehicle_id` **100%**; `trip`/`trip_id`/`route_id` **96.7%** (119/123); `stop_id`/`current_status` **0%** |

Sibling feeds (same window): trips HTTP 200, 197 entities, age ~22s; alerts HTTP 200, 2 entities, age ~22s.

### Poller shape comparison (PR #42)

Normalized envelope matches the poller’s documented contract-of-code:

- Envelope: `{topic, feed, key, record}` with `topic=detroit.transit.raw.vehicle_positions`, `agency_id=DDOT`.
- Record key union observed: `agency_id`, `bearing`, `entity_id`, `feed_timestamp`, `ingest_ts`, `is_deleted`, `latitude`, `longitude`, `position`, `route_id`, `speed`, `timestamp`, `trip`, `trip_id`, `vehicle`, `vehicle_id`.
- Flink typed view (`flink/sql/02a_create_raw_vehicle_positions.sql`) fields are present when the feed supplies them; live feed simply does not populate `stop_id` / `current_status` (0/123) — not a poller bug.

Kafka sink flattens `topic`/`feed`/`key` **plus** record fields into the message value (see `sinks/kafka.py`), which is what Flink’s `JSON_VALUE($.entity_id)` path expects.

### ODCS claim

**There is no ODCS (or ODPS) for Detroit Transit Live / vehicle positions in the repo.**  
PR #42 verify gate was `ODPS/ODCS: SKIP`. BACKLOG item 5 remains open. The only ODCS present is telemetry (`data-products/telemetry/contracts/telemetry-signals.odcs.yaml`), unrelated to GTFS-RT.

### Freshness / count notes

- Feed is live and fresh (age 3s at pull).
- Entity count **123** now vs PR #42 smoke **124** — consistent with a live fleet snapshot, not a schema break.
- PR #52’s **38** is a Kafka retained-message figure from ~05:42Z (overnight Detroit), not a claim about midday feed size; see §4.

### Verdict — **PASS-WITH-NOTES**

Live protobuf shape and freshness match what the poller decodes and emits. **Mismatch:** no ODCS contract documents that shape (BACKLOG **17** / existing item **5**).

---

## 2. City of Detroit open data portal layers (vs PR #50)

### Method

- Live ArcGIS `returnCountOnly` + metadata + sample queries against the three pinned FeatureServer URLs in `DATA_SOURCES.md` / `tools/dimensions/*.py`.
- Compared to committed snapshots under `data/dimensions/` and PR #50 claimed counts.

### Counts

| Layer | Live portal count | Snapshot `record_count` | PR #50 claim | Match |
| --- | --- | --- | --- | --- |
| Schools (`Primary_and_Secondary_Schools/FeatureServer/0`) | **203** | **203** (`retrieved_at=2026-12-12T02:05:44Z`) | 203 | Yes |
| DDOT Bus Stops | **5107** | **5107** | 5,107 | Yes |
| Parcels (Current) | **380445** | **380445** | 380,445 | Yes |

### Schools (emphasis)

- Live layer fields include CEPI `ENTITY_CODE` plus directory attributes; loader requests the documented key set and requires non-empty `ENTITY_CODE`.
- Snapshot: **203** unique `entity_code` values, **0** nulls; live `ENTITY_CODE IS NULL OR ''` count = **0**.
- Sample OBJECTID 1–5: snapshot attributes + lon/lat **byte-equal** to live query results after the loader’s normalize rules (strip address, round lon/lat to 6 dp).
- **Intentional projection (not a count mismatch):** live also has `ZIP_FOUR`, `EDUCATIONAL_SETTINGS`, `RELIGIOUS_ORIENTATION`, `ADDRESS_ID` — not requested by `OUT_FIELDS` and absent from the snapshot. Documented as CEPI-keyed schools dim, not a full-column dump.

### Bus stops & parcels

- Bus-stop sample `ObjectId` rows: `bus_stop_id` and amenity fields match live; geometry projected to `lon`/`lat`.
- Parcels: snapshot has **0** missing centroids; five `object_id` spot-checks match live `parcel_number`, `address`, and server centroid lon/lat exactly. (Querying by `parcel_number` string is fragile due to punctuation; `object_id` is the reliable join.)

### Verdict — **PASS**

Portal record counts and key fields match what the loaders produce and what PR #50 documented. No backlog item for count/key-field drift.

---

## 3. ODPS / ODCS Bitol schema validation (independent, strict)

### Method (replicate gate; do not trust CI alone)

1. Discover all `*.odps.yaml` / `*.odcs.yaml` under the repo (excluding `.git`).
2. Fetch official schemas:
   - ODPS: `https://raw.githubusercontent.com/bitol-io/open-data-product-standard/main/schema/odps-json-schema-v1.1.0.json` (HTTP 200)
   - ODCS: `https://raw.githubusercontent.com/bitol-io/open-data-contract-standard/main/schema/odcs-json-schema-v3.2.0.json` (HTTP 200)
3. Validate each document with `jsonschema.Draft201909Validator` (same draft the schemas declare; same approach as `tools/verify/check_odps_odcs.py`).
4. List **every** error (no truncation). Also ran `tools/verify/check_odps_odcs.sh` for comparison.

### Files found

| File | Kind |
| --- | --- |
| `data-products/telemetry/mesh.telemetry.odps.yaml` | ODPS |
| `data-products/telemetry/contracts/telemetry-signals.odcs.yaml` | ODCS |

No other ODPS/ODCS manifests exist (including none for Transit Live / vehicle positions).

### Validation errors

**None.** Every file: **0** errors.

```text
PASS ODPS: data-products/telemetry/mesh.telemetry.odps.yaml (0 errors)
PASS ODCS: data-products/telemetry/contracts/telemetry-signals.odcs.yaml (0 errors)
PASS: ODPS/ODCS manifests valid against Bitol schemas
```

Repo gate script exit code: **0** (matches independent run).

### Notes (not schema failures)

- Telemetry ODPS `managementPorts` still use `catalog.example.com` / `observe.example.com` placeholders — allowed by the schema, but not production endpoints.
- Absence of Transit Live ODPS/ODCS is a **coverage** gap, not a schema validation failure (BACKLOG **5** / **17**).

### Verdict — **PASS**

---

## 4. PR #52 claim — 38 records on `detroit.transit.raw.vehicle_positions`

### Claim (PR body + CYCLELOG)

> DDOT produce (`--feeds vehicles`) → **38** records emitted  
> Raw topic watermarks → **retained_messages=38** (6 partitions)  
> `verify_topic_message_count.py` → **PASS** (`polled=1`, `retained_messages=38`)

### Evidence searched

| Source | Result |
| --- | --- |
| GitHub Actions `ingest-pollers` workflow runs | **`total_count=0`** — workflow has **never** been executed (dispatch from the PR agent got HTTP **403**) |
| PR #52 check runs | Only **`verify-gate`** (runs `48937782839`, `48937801966`) — HTTP 200 on DDOT URLs + Bitol/terraform checks; **no Kafka produce, no watermark, no “38”** |
| PR #52 files | Workflow + CI helper scripts + CYCLELOG only — no committed produce logs |
| Agent transcript `bc-5e6e9f1f-…` (author of #52) | Local VM produce + verify against Confluent using downloaded `terraform-state` artifact |

### What the agent transcript actually logged

**Produce command** (`python3 -m ddot_gtfsrt --once --sink kafka --feeds vehicles …`): exit `0`, but captured stdout has **no vehicle count** (`bootstrap=…`, `ddot_exit=0` only). The phrase “38 vehicles produced” appears in agent **thinking/summary**, not in tool output.

**First verify:** `messages=1` / `verify_pass` (min_messages=1) — proves ≥1 message, not 38.

**Second verify (only tool output that prints 38):**

```text
verify_watermarks topic=detroit.transit.raw.vehicle_positions retained_messages=38 partitions=6
verify_count topic=detroit.transit.raw.vehicle_positions polled=1 retained_messages=38
verify_pass topic=detroit.transit.raw.vehicle_positions polled=1 retained_messages=38 min_messages=1
```

Open311 `2000` **is** tool-backed (`fetched=2000` / `open311_file_sink_records=2000`) for **file sink only**.

### What this does prove

- At ~2026-12-12T05:42Z, from an agent VM with live cluster credentials, a Kafka watermark sum on `detroit.transit.raw.vehicle_positions` reported **38** retained messages across **6** partitions, and a consumer polled **≥1** message.
- A local DDOT Kafka produce invocation exited successfully against bootstrap `lkc-81owqp7.us-east-1.aws.public.confluent.cloud:9092`.
- The `ingest-pollers.yml` workflow **file** was added; the verify helpers exist.

### What this does **not** prove

- That **GitHub Actions `ingest-pollers`** ever produced or verified the 38 (zero runs; dispatch 403).
- That the produce step itself emitted exactly 38 records (no produce log line with that count; PR #42-era midday feeds were ~124; this audit’s midday pull was **123** — 38 is consistent with overnight fleet size **or** with retained topic state, but was not printed by the producer).
- That all 38 retained messages were written by that single produce (no pre-produce empty-topic baseline in the transcript).
- Ongoing / scheduled ingest health (schedule exists in YAML; never observed running).
- Anything about Open311 on Kafka (explicitly file-sink; civic topic not in Terraform).

### Verdict — **UNPROVEN** (as a CI/workflow claim) / **partially corroborated** (agent-VM watermark only)

Mismatch → BACKLOG **18** (durable Actions re-verify) and **19** (separate produce count from retained watermark; baseline before produce).

---

## Reproduction commands

```bash
# 1) Live vehicles protobuf + decode
curl -fsSL -A 'data-verification/1.0' -o /tmp/vehicles.pb \
  https://www.myddotbus.com/gtfsrt/vehicles

# 2) Portal counts
for U in \
  'Primary_and_Secondary_Schools/FeatureServer/0' \
  'DDOT_Bus_Stops/FeatureServer/0' \
  'Parcels_Current/FeatureServer/0'
do
  curl -fsSL "https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services/${U}/query?where=1%3D1&returnCountOnly=true&f=json"
  echo
done

# 3) Independent Bitol validation (same schemas as the gate)
python3 tools/verify/check_odps_odcs.py
# or: bash tools/verify/check_odps_odcs.sh

# 4) PR #52 Actions evidence
gh api repos/BlakeItOut/agents-running-a-data-mesh-demo/actions/workflows/ingest-pollers.yml/runs \
  --jq '.total_count'
```

---

## Artifacts retained on the verifying agent (not committed)

Under `/tmp/data-verify/`: `vehicles.pb`, `vehicles_summary.json`, `portal_live.json`, `normalized_sample.json`, `odcs_odps_validation.json`.
