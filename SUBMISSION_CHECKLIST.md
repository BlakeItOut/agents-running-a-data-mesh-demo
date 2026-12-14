# Streamhouse Builders Day 2026 — submission field map

Current form values are in [SUBMISSION.md](SUBMISSION.md). This file is the field map from PR #69, verified **2026-12-12** against `main` @ `c2bc2be` and Actions run [48986857055](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48986857055). Where a status here differs from SUBMISSION.md, use SUBMISSION.md.

**Deadline:** Sun Dec 13, 2026 11:59 PM PST ([STEERING.md](STEERING.md) / [PLAN.md](PLAN.md) C8).

**Submit hold (Blake, 1:22 PM PT Dec 13, 2026).** No agent submits the form. **ready** means Blake can paste the artifact. It is not permission for an agent to submit. The finish line is a complete, verified, unsubmitted package. The submit waits for Blake's explicit go via Atlas.

**Status legend**

| Status | Meaning |
| --- | --- |
| **ready** | Blake can paste this artifact. An agent still must not submit the form. |
| **artifact exists but stale** | Something related exists, but it is wrong, outdated, auth-walled, or not form-ready |
| **missing** | No submit-ready artifact |

---

## 1. Public repo link

| | |
| --- | --- |
| **Status** | **ready** |
| **Exact artifact** | Public GitHub repository |
| **Evidence link** | https://github.com/BlakeItOut/agents-running-a-data-mesh-demo |
| **Verified** | `gh repo view` → `visibility: PUBLIC`, `isPrivate: false`; anonymous HTTP `200` on the HTML URL and on raw file URLs under `/main/` |

Paste that URL into the form.

---

## 2. Stream Lineage screenshot

| | |
| --- | --- |
| **Status** | **missing** (console URL only — not a public screenshot) |
| **What exists** | Auth-walled Confluent Cloud Stream Lineage **targets** documented for capture |
| **Screenshot source (to capture)** | Prefer cluster lineage: https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage |
| **Alternate UI entry** | Enriched topic → Explore Stream Lineage: https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/topics/detroit.transit.enriched.vehicle_positions |
| **Flink statement detail** | https://confluent.cloud/environments/env-n9y8kv/flink/statements/detroit-transit-enrich-vehicle-positions?computePoolId=lfcp-mvx85ox |
| **Repo pointers** | [docs/runbooks/flink-enrichment.md](docs/runbooks/flink-enrichment.md) · [flink/README.md](flink/README.md) · Actions job summary in [48986857055](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48986857055) |
| **Verified** | URLs resolve HTTP `200` but serve the Confluent **login** shell (not a public image). **No** `.png` / hosted screenshot artifact in the repo. A derived graph (statement inputs and outputs, not the console PNG) is [flink/agents/lineage.json](flink/agents/lineage.json). The form still needs a public image. |

**Form need:** a **public** hosted image link (or upload). The console URL alone is not a screenshot.

---

## 3. Streaming Agents and/or Lightning Tables

| | |
| --- | --- |
| **Status** | **ready** — Streaming Agent and Lightning Table are both live. |
| **What this entry uses** | DDOT poller → Kafka → Flink Materialized Table (`flink/sql/03_enrich_vehicle_positions.sql`) → Streaming Agent (`flink/agents/`) → `detroit.transit.insights`. The same enriched topic has a Lightning Table. |
| **Streaming Agents** | Live. Model `detroit_transit_llm` (`provider=CONFLUENT`, `confluent.model=amazon.nova-micro`). Agent `detroit_transit_live_agent`. Statements `detroit-transit-live-insights` and `detroit-transit-live-alert-insights` were **RUNNING**. Consumed rows have `agent_status=SUCCESS`. Read-back: [flink/agents/README.md](flink/agents/README.md). Repo-local Python under `agents/` is still a separate pipeline. |
| **Lightning Tables** | **Enabled.** `confluent_rtce_topic.enriched_vehicle_positions` on `detroit.transit.enriched.vehicle_positions` (AWS us-east-1, env `env-n9y8kv`, cluster `lkc-81owqp7`). Phase **ACTIVE** at 2026-12-13T14:23:45Z. Read-back: [49121098330](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49121098330) (`GET /rtce/v1/rtce-topics`). Create: [49120509810](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/49120509810) (plan 1 to add, 0 to change, 0 to destroy). Proof file: [`docs/evidence/lightning-enriched.proof.json`](docs/evidence/lightning-enriched.proof.json). |
| **Honest form answer** | Both are in the path: a Streaming Agent writes `detroit.transit.insights`, and a Lightning Table serves the enriched vehicle-positions topic. |

---

## 4. Connector(s) used

| | |
| --- | --- |
| **Status** | **ready** to describe (with one caveat) |
| **Confluent managed connectors** | **None.** `terraform/` has **no** `confluent_connector` / datagen resources. Live ingest is custom producers, not Kafka Connect. |
| **What actually feeds Kafka** | 1) **DDOT GTFS-RT poller** — [`ingest/ddot_gtfsrt/`](ingest/ddot_gtfsrt/) → `detroit.transit.raw.vehicle_positions` (+ alerts when enabled). Topics/URLs: [`ingest/ddot_gtfsrt/ddot_gtfsrt/topics.py`](ingest/ddot_gtfsrt/ddot_gtfsrt/topics.py). Live wiring: [`.github/workflows/ingest-pollers.yml`](.github/workflows/ingest-pollers.yml) (PR #52; CYCLELOG vehicles=38). 2) **GTFS dim publisher** — [`tools/dimensions/publish_gtfs_dims.py`](tools/dimensions/publish_gtfs_dims.py) → compacted `detroit.transit.dim.gtfs_routes` / `detroit.transit.dim.gtfs_stops` (published in Flink deploy run). |
| **Open311 deployment pending** | [Detroit Open311](data-products/open311/README.md) declares `detroit.civic.open311.requests` and has a Kafka producer and read-back check. Do not list it as live on Confluent Cloud until a scoped apply and a nonzero Open311 read-back on `lkc-81owqp7` are recorded. |
| **Stale docs (do not paste)** | [README.md](README.md) / [CLAUDE.md](CLAUDE.md) / [docs/setup/TERRAFORM_GUIDE.md](docs/setup/TERRAFORM_GUIDE.md) still describe **37 datagen connectors** from an older scaffold narrative. That is **not** what this Detroit-transit environment runs. |

**Form paste suggestion:** “No Confluent Connect connectors. Custom DDOT GTFS-RT poller → `detroit.transit.raw.vehicle_positions`; custom GTFS static dim publisher → `detroit.transit.dim.gtfs_*`.”

---

## 5. Pasted Flink query (verbatim source)

| | |
| --- | --- |
| **Status** | **ready** |
| **Verbatim source** | Entire file [`flink/sql/03_enrich_vehicle_positions.sql`](flink/sql/03_enrich_vehicle_positions.sql) |
| **Raw (copy/paste)** | https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/main/flink/sql/03_enrich_vehicle_positions.sql |
| **Blob** | https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/blob/main/flink/sql/03_enrich_vehicle_positions.sql |
| **Live name** | Statement `detroit-transit-enrich-vehicle-positions` (**RUNNING**) |
| **Verified** | Raw URL HTTP `200`; matches tip of `main`; deploy read-back in [48986857055](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48986857055) |

Paste the file contents (comments optional; SQL body is the submission query).

---

## 6. Pasted schema (verbatim source)

| | |
| --- | --- |
| **Status** | **ready** (use the live Materialized Table column list) |
| **Verbatim source (authoritative)** | Column definitions inside [`flink/sql/03_enrich_vehicle_positions.sql`](flink/sql/03_enrich_vehicle_positions.sql) — the `CREATE OR ALTER MATERIALIZED TABLE \`detroit.transit.enriched.vehicle_positions\` (... )` field list (`key` **BYTES**, … `enriched_ts` TIMESTAMP_LTZ(3)). Same raw URL as §5. |
| **Stale alternate — do not paste for live state** | [`flink/sql/02b_create_enriched_vehicle_positions.sql`](flink/sql/02b_create_enriched_vehicle_positions.sql) — older `CREATE OR REPLACE TABLE` with `key` **STRING** + watermark / json-registry options. **Does not match** the live Materialized Table key type. Status of this file alone: **artifact exists but stale**. |
| **Not for this form field** | [`agents/schemas/*.avsc`](agents/schemas/) — Python agent-pipeline Avro, unrelated to Detroit transit enriched positions. |
| **Schema Registry export** | **missing** as a committed dump. Topic uses Flink/inferred + `json-registry` in older DDL; no checked-in SR subject JSON for the enriched topic. Prefer the Materialized Table DDL columns for the paste. |

---

## 7. App screenshot

| | |
| --- | --- |
| **Status** | **ready to paste after this file is on `main`** |
| **Runnable UI** | [ui/index.html](ui/index.html) — one screen with prompt bar, map, current-state board, and opportunity feed. `./ui/serve.sh` serves it at http://127.0.0.1:8080/. |
| **Desktop image** | [docs/evidence/ui/app-screenshot-desktop.png](docs/evidence/ui/app-screenshot-desktop.png) |
| **Mobile image** | [docs/evidence/ui/app-screenshot-mobile.png](docs/evidence/ui/app-screenshot-mobile.png) |
| **Form URL (desktop)** | https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/main/docs/evidence/ui/app-screenshot-desktop.png |
| **What the picture shows** | Public DDOT GTFS-RT positions joined in this process to local GTFS files. The amber line states that this screen does **not** read the Kafka topic `detroit.transit.enriched.vehicle_positions`. Schools, stops, and parcels are committed dimension snapshots. Ranks are computed on the page. The committed images are the dark restyle of that screen. |

Paste the desktop raw URL. It returns the image only after the commit that adds the PNG is on `main`. Until then, the same path on the open PR branch is the public file.

---

## 8. Business-problem paragraph

| | |
| --- | --- |
| **Status** | **missing** — **Blake only (HUMAN)** |
| **Owner** | Blake writes this in his own words for the competition form. |
| **Rule** | AI draft is disqualifying ([PLAN.md](PLAN.md), [RISK.md](RISK.md), [STEERING.md](STEERING.md)). |
| **This checklist** | No draft text provided. Agents must not invent or “pre-write for review.” |

---

## Link verification summary (2026-12-12)

| Link | Result |
| --- | --- |
| https://github.com/BlakeItOut/agents-running-a-data-mesh-demo | **200**, public |
| https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/main/flink/sql/03_enrich_vehicle_positions.sql | **200** |
| https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/main/flink/sql/02b_create_enriched_vehicle_positions.sql | **200** (file stale vs live) |
| https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/stream-lineage | **200** login shell (auth-walled) |
| https://confluent.cloud/environments/env-n9y8kv/clusters/lkc-81owqp7/topics/detroit.transit.enriched.vehicle_positions | **200** login shell (auth-walled) |
| Public lineage screenshot URL | **none** |
| Public app screenshot URL | file `docs/evidence/ui/app-screenshot-desktop.png`; raw `main` URL in §7 |

---

## Scoreboard (form readiness)

| Field | Status |
| --- | --- |
| Public repo link | ready |
| Stream Lineage screenshot | missing |
| Streaming Agents / Lightning Tables | ready (Streaming Agent live and Lightning Table ACTIVE; see §3) |
| Connector(s) | ready (custom pollers; zero managed Connect) |
| Flink query paste | ready |
| Schema paste | ready (from §5 DDL; 02b stale) |
| App screenshot | image in repo; raw `main` URL in §7 |
| Business-problem paragraph | missing — Blake HUMAN |

Next actions for every non-ready field: [BACKLOG.md](BACKLOG.md) (ordered by deadline risk).
