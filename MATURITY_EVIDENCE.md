# MATURITY EVIDENCE — Detroit Transit Live + Opportunity Scan inputs

**Bottom line:** no product the Opportunity Scan depends on is proven at M3, and none is proven above M0. **Detroit Transit Live is M0**: the source is connected, but it is intermittent, has no ODPS manifest, and its output drifts from its own DDL. **Schools, 311, demolitions, and land bank are below M0**: none of them reaches Confluent. Under the composite promotion rule, the Opportunity Scan has **zero eligible input ports** as of this capture.

| Field | Value |
| --- | --- |
| Live capture | `2026-12-13T14:27:41Z` (06:27 PST), Actions run [49121511725](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49121511725) (`maturity-evidence` workflow, read-only) |
| Target | env `env-n9y8kv`, cluster `lkc-81owqp7`, Flink pool `lfcp-mvx85ox`, SR `lsrc-yoxm98j` (ESSENTIALS) |
| Raw outputs | [`docs/maturity-evidence/run-49121511725/`](docs/maturity-evidence/run-49121511725/) (see [file index](#raw-read-back-outputs)) |
| Ladder | `MATURITY.md` at PR [#40](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/40) head `4594636`. **It is not on `main`**, so no gate enforces it today (BACKLOG #9). |
| Role / cost class | `audit` / `operating` (Sunday verification wave). Confluent spend: read-only consumption of under 3,000 records across three captures, plus REST calls. No statements, topics, or keys were created. This rounds to $0 against BUDGET A2. |
| Lifecycle events | `agent.cycle.started` and `agent.cycle.completed` envelopes in [`docs/maturity-evidence/agent-lifecycle-events.jsonl`](docs/maturity-evidence/agent-lifecycle-events.jsonl) (file sink; this VM has no Kafka credentials) |

Verdict rule: a level counts only when **live** evidence proves every criterion for it and for each level below. Committed YAML, CYCLELOG claims, and green CI do not count on their own (STEERING: prove it works).

---

## Verdicts

| Product | Claimed | **Proven (live)** | Eligible as Opportunity Scan input (≥ M3)? | Blocking gaps |
| --- | --- | --- | --- | --- |
| **Detroit Transit Live** (raw → enriched vehicle positions + GTFS dims) | none (no manifest) | **M0** | **No** | No ODPS (M1); no ODCS (M2); stale for 5.2 h; producer runs about twice a day; enriched output is Avro while the DDL declares `json-registry`; Kafka key is null; stop enrichment is 0%; schools layer not joined; lineage unprovable |
| **Schools** (city portal layer) | none | **below M0** | **No** | Only a git snapshot (`data/dimensions/schools.json`, 203 records, retrieved `2026-12-12T02:05:44Z`); no topic; no ODPS or ODCS |
| **311** (Improve Detroit / SeeClickFix Open311) | none | **below M0** | **No** | Poller writes to a runner-local file that is discarded after each run; provisional topic `detroit.civic.raw.open311_requests` does not exist; no ODPS or ODCS |
| **Demolitions** | none | **below M0** | **No** | No loader, topic, or manifest. Only a static UI fixture on unmerged PR [#45](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/45) (`ui/data/demolitions.json`) |
| **Land bank** (DLBA; parcels spine) | none | **below M0** | **No** | No DLBA loader. Parcels exist only as a git snapshot (`parcels.json.gz`, 380,445 records, `2026-12-12T01:43:15Z`); no topic; no manifest |
| *Detroit Opportunity Scan (composite)* | none | *not assessable* | — | No ODPS; with zero M3+ inputs it may not declare any input port |

---

## Detroit Transit Live — M0

### What the live evidence proves

- **The source is connected.** `detroit.transit.raw.vehicle_positions` holds **215** retained records across 6 partitions. The newest record is `2026-12-13T09:13:16.589Z`.
- **Enrichment runs when raw data arrives.** The Metrics API shows `received_records` on the enriched topic in exactly the hours raw data arrived: **135** on Dec 12 21:00 and **42** on Dec 13 09:00, matching raw 1:1. The newest enriched record lands **~1 s** after the newest raw record. The enriched topic holds **223** records.
- **The route join is correct.** 27 of 50 sampled enriched records have a `route_id`, and all 27 carry `route_long_name` and `route_color` from `dim.gtfs_routes`. The other 23 have a null `route_id` from the feed itself (vehicle not on a trip).

### Why it is not M1, M2, or M3

| Criterion | Level | Live result | Verdict |
| --- | --- | --- | --- |
| ODPS manifest validates | M1 | No Transit Live ODPS on `main`. `check_odps_odcs.sh` only sees `build-events` and `mesh.telemetry`. The only related draft (`detroit-transit-vehicle-positions.odps.yaml`) is on unmerged PR [#34](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/34). | **FAIL** |
| ODCS on every output port | M2 | None on `main`. PR #34's draft ODCS targets topic `transportation.detroit.vehicle_positions.enriched`, which **does not exist** (live topic: `detroit.transit.enriched.vehicle_positions`). It also requires `event_id`, which is **absent** from the live schema. | **FAIL** (would drift even if landed) |
| Data flowing / feed liveness | M3 | Newest raw record is **18,865 s old (5.2 h)** at capture. Only **2** produce bursts in 24 h (`ingest-pollers` cron `*/30` actually fired at `2026-12-12T21:16Z` and `2026-12-13T09:12Z`). Each run is a single `--once` poll of about 42 vehicles. | **FAIL — stale** |
| Data-quality rules in the ODCS | M3 | No ODCS, so no rules. | **FAIL** |
| Lineage visible in Confluent Cloud | M3 | Schema Registry `/subjects` and Stream Catalog `/catalog/v1/search` return **HTTP 401** with every credential in state (Cloud API key, cluster admin key). Terraform provisions **no SR API key**. No consumer groups exist. Before today's 14:00 hour, the enriched topic shows **zero** `sent_records`, so it had no downstream consumer. No committed lineage screenshot. | **UNPROVEN** |
| SLA in contract; bindable | M4 | No contract. | **FAIL** |

### Contract and declaration drift found in sampled payloads

These are recorded for the owning builders. This PR does not fix product code.

1. **Enriched value format.** `flink/sql/02b_create_enriched_vehicle_positions.sql` declares `'value.format' = 'json-registry'`. All **50/50** sampled values are SR-framed (schema id `100001`) **binary Avro**: each decodes exactly, byte for byte, as a record of `["null", T]` unions in `03_enrich_vehicle_positions.sql` column order. The `CREATE OR ALTER MATERIALIZED TABLE` in `03` sets no format, so the declared format does not describe the topic.
2. **Enriched Kafka key is null.** **50/50** records have a null key. `03` computes `key BYTES` from `vehicle_id`, but it is written into the value, not the Kafka key. Consumers cannot rely on per-vehicle partitioning or compaction.
3. **Stop enrichment never fires.** `stop_id`, `stop_name`, `stop_lat`, `stop_lon`, and `current_status` are null in **50/50** enriched records. The raw payload never carries `stop_id` or `current_status` (**0/50** raw samples), although the typed view `02a` reads `$.stop_id` and `$.current_status`. The join on `dim.gtfs_stops` (5,120 stops) therefore cannot match.
4. **Dimension format.** `01a` and `01b` declare `json-registry` for `dim.gtfs_routes` and `dim.gtfs_stops`. Live values are **plain JSON with no SR header** (0/37 and 0/50 framed).
5. **Empty declared outputs.** `detroit.transit.service_alerts` and `detroit.transit.data_products` have **0** retained records. `ingest-pollers` only polls the `vehicles` feed.
6. **Flink statement state.** The enrichment statement `detroit-transit-enrich-vehicle-positions` is `COMPLETED` (`CREATE_OR_ALTER_MATERIALIZED_TABLE`, re-created `2026-12-13T05:43:09Z`). **No enrichment statement is `RUNNING`.** The background materialization is inferred only from hourly metrics, not from a statement or job phase. CYCLELOG / PR #67's "RUNNING" claim is still documentation drift (also flagged in RECONCILIATION.md).
7. **Typed side-effect topics.** `detroit_transit_{raw_vehicle_positions,dim_gtfs_routes,dim_gtfs_stops}_typed` are listed by Kafka REST, but the broker answers `UNKNOWN_TOPIC_OR_PART` for partition 0. They are not in Terraform.
8. **Undeclared activity on the cluster.** During the audit window another agent created, dropped, and re-created `detroit.transit.insight_input`: 151 records at 14:22Z, then gone from the topic list at 14:27Z. Its statements: `detroit-transit-insight-input-copy` went **RUNNING** in the first capture and **FAILED** in the second, and `detroit-transit-tumble-probe` is **FAILED** (SQL parse error on `/*+`). Nothing on `main` declares these.
9. **Schools layer.** STEERING defines Transit Live as GTFS-RT + static GTFS + the city portal schools layer. Schools never reach Kafka, so the product as defined is incomplete even at M0.

### What is missing for Transit Live to reach M3 (in order)

1. **M1:** an ODPS v1.1.0 manifest for Transit Live on `main` with output ports for `detroit.transit.enriched.vehicle_positions`. PR #34 is the nearest candidate but must be retargeted to the real topic.
2. **M2:** an ODCS for that port whose schema matches the **live** Avro schema (`03` columns, `event_ts`/`enriched_ts` as timestamp-millis), with format `avro` (or change the producer to match `json-registry`), plus ownership.
3. **M3:**
   - A data-quality section, for example `vehicle_id` not null, a `latitude`/`longitude` Detroit bbox, and route-join completeness on non-null `route_id`.
   - A continuous producer, not a twice-daily `--once` GitHub cron. Freshness should be measured in minutes; the current lag is 5.2 h.
   - An SR-scoped API key (or a committed console screenshot) proving SR subjects and Stream Lineage for raw → Flink → enriched.
   - Promotion logged in CYCLELOG with this kind of evidence.
4. Fix or remove the stop-join and `service_alerts` claims. As live today they are empty.

---

## Opportunity Scan inputs other than transit

| Input | What exists | Live Confluent evidence | Missing for M3 |
| --- | --- | --- | --- |
| **Schools** | `tools/dimensions/load_schools.py` → `data/dimensions/schools.json` (203 records, `2026-12-12T02:05:44Z`, ArcGIS `Primary_and_Secondary_Schools`) | **None.** No schools topic in the live topic list; 0 `received_records` | A topic plus a publisher (like `publish_gtfs_dims.py`), ODPS, ODCS with DQ, a refresh cadence declared as SCD freshness, lineage |
| **311** | `ingest/open311` poller. Latest scheduled run fetched **2,000** requests into `out/open311/*.jsonl` on the runner, which is discarded when the job ends | **None.** `detroit.civic.raw.open311_requests` is not created (not in Terraform); 0 records on the cluster | Terraform topic, Kafka sink in the poller, continuous schedule, ODPS, ODCS with DQ, lineage |
| **Demolitions** | Static fixture `ui/data/demolitions.json` on unmerged PR #45 only | **None** | Source selection (DATA_SOURCES.md lists it as a daily portal republish, not real-time), loader, topic, ODPS, ODCS |
| **Land bank** | No DLBA loader. `parcels.json.gz` (380,445 records) as a git snapshot | **None** | Source, loader, topic, ODPS, ODCS. Parcels need a publisher as well |

**Consequence:** the Opportunity Scan can claim **no proven inputs**. Any submission narrative showing Opportunity Scan results is built from snapshots or fixtures, not governed live products, and should say so.

---

## Appendix: platform products (claimed levels on `main`)

These are not Opportunity Scan inputs. They are the only manifests that claim a level, so they are checked for overclaim.

| Product | Claimed | Static gate (`check_odps_odcs.sh`, run 2026-12-13) | Live | Verdict |
| --- | --- | --- | --- | --- |
| `build-events` (`detroit.transit.ops.events`) | M2 | ODPS PASS, ODCS PASS, binding PASS. The ODCS also has `quality` and `slaProperties` | Topic has **2** records, both produced at about 14:25Z today (`agent.cycle.started` + `agent.cycle.completed` from the submission agent, PR #82). **2/2 conform** to `event-envelope.schema.json` and ODCS required fields | **M2 holds.** M3 is unproven: lineage is unprovable (SR 401), and only minutes of liveness exist |
| `mesh.telemetry` | M2 | ODPS PASS, ODCS PASS, binding PASS | Planned topic `mesh.telemetry.signals` is **not on the cluster** | **M2 holds. Cannot be M3** until the topic exists |

---

## Raw read-back outputs

All captured by `tools/verify/maturity_readback.py` in Actions run [49121511725](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49121511725) (artifact `maturity-evidence-49121511725`, 14-day retention). Credentials came from the `terraform-state` artifact (PR #52 pattern), were masked, and were scrubbed after the run.

| File | Contents |
| --- | --- |
| [`capture.json`](docs/maturity-evidence/run-49121511725/capture.json) | Capture time, env, cluster, pool, run id, SHA |
| [`topic-list.json`](docs/maturity-evidence/run-49121511725/topic-list.json) | Kafka REST topic list |
| [`topics-freshness.json`](docs/maturity-evidence/run-49121511725/topics-freshness.json) | Per-partition low/high watermarks, retained counts, newest record timestamp and age |
| [`samples/*.jsonl`](docs/maturity-evidence/run-49121511725/samples/) | Up to 50 newest records per topic (decoded JSON, or base64 binary with SR schema id) |
| [`flink-statements.json`](docs/maturity-evidence/run-49121511725/flink-statements.json) | Every statement in the env: phase, `sql_kind`, created/updated, SQL text |
| [`metrics-received-records-24h.json`](docs/maturity-evidence/run-49121511725/metrics-received-records-24h.json), [`metrics-sent-records-24h.json`](docs/maturity-evidence/run-49121511725/metrics-sent-records-24h.json) | Metrics API hourly produce/consume per topic, last 24 h. **Note:** the `2026-12-13T14:00` `sent_records` bucket includes this audit's own reads |
| [`consumer-groups.json`](docs/maturity-evidence/run-49121511725/consumer-groups.json) | Kafka REST consumer groups (none) |
| [`connectors.json`](docs/maturity-evidence/run-49121511725/connectors.json) | Managed connectors (none) |
| [`schema-registry-lineage-probe.json`](docs/maturity-evidence/run-49121511725/schema-registry-lineage-probe.json) | SR cluster metadata; `/subjects` and Stream Catalog probe HTTP status per credential |
| [`conformance.json`](docs/maturity-evidence/run-49121511725/conformance.json) | Output of `tools/verify/maturity_conformance.py` over the samples |
| [`../ingest-pollers-history.txt`](docs/maturity-evidence/ingest-pollers-history.txt) | `ingest-pollers` run history and DDOT/Open311/verify log lines |
| [`../ref-pr34-vehicle-positions-enriched.snapshot.yaml`](docs/maturity-evidence/ref-pr34-vehicle-positions-enriched.snapshot.yaml) | Copy of PR #34's draft enriched ODCS, used only as the drift reference |

Metrics excerpt (`received_records`, non-zero hours, last 24 h):

```
2026-12-12T14:00 detroit.transit.dim.gtfs_routes            37
2026-12-12T14:00 detroit.transit.dim.gtfs_stops           5120
2026-12-12T14:00 detroit.transit.enriched.vehicle_positions 46
2026-12-12T21:00 detroit.transit.raw.vehicle_positions     135
2026-12-12T21:00 detroit.transit.enriched.vehicle_positions 135
2026-12-13T09:00 detroit.transit.raw.vehicle_positions      42
2026-12-13T09:00 detroit.transit.enriched.vehicle_positions 42
2026-12-13T14:00 detroit.transit.insight_input             151
2026-12-13T14:00 detroit.transit.ops.events                  2
```

### Reproduce

```bash
# Live (Actions only; needs CONFLUENT_CLOUD_* secrets + terraform-state artifact)
#   re-run workflow "maturity-evidence" (workflow_dispatch or a PR touching it)
gh run download <run_id> -D /tmp/ev
# Offline conformance over the downloaded samples
python3 tools/verify/maturity_conformance.py /tmp/ev/maturity-evidence-<run_id> \
  --draft-enriched-odcs docs/maturity-evidence/ref-pr34-vehicle-positions-enriched.snapshot.yaml
```

Earlier capture [49121373448](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49121373448) (`14:26:13Z`) showed the same counts and freshness for every Transit Live topic. The differences were the transient `insight_input` topic and its statement phase.
