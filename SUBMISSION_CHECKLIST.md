# Streamhouse Builders Day 2026 — submission field map

Field-by-field map from the competition form to the **exact** repo artifact or live page that satisfies it. Verified **2026-12-12** against `main` @ `c2bc2be` and Actions run [48986857055](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48986857055).

**Deadline:** Sun Dec 13, 2026 11:59 PM PST ([STEERING.md](STEERING.md) / [PLAN.md](PLAN.md) C8).

**Status legend**

| Status | Meaning |
| --- | --- |
| **ready** | Can paste / submit as-is from the linked artifact |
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
| **Verified** | URLs resolve HTTP `200` but serve the Confluent **login** shell (not a public image). **No** `.png` / hosted screenshot artifact in the repo. Enrichment is live (`detroit-transit-enrich-vehicle-positions` = `RUNNING` in run artifact `statement-phases.json`), so a lineage graph *should* be capturable once Blake is signed in. |

**Form need:** a **public** hosted image link (or upload). The console URL alone is not a screenshot.

---

## 3. Streaming Agents and/or Lightning Tables

| | |
| --- | --- |
| **Status** | **missing** for both competition products |
| **What this entry actually uses** | **Flink Materialized Table** enrichment only — `CREATE OR ALTER MATERIALIZED TABLE` in [`flink/sql/03_enrich_vehicle_positions.sql`](flink/sql/03_enrich_vehicle_positions.sql). Live statement `detroit-transit-enrich-vehicle-positions` = **RUNNING** ([48986857055](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48986857055) → `artifacts/verify-confluent/flink-enrichment/statement-phases.json`). |
| **Streaming Agents** | **Do not exist yet.** No `CREATE AGENT` / `CREATE MODEL` / `AI_RUN_AGENT` SQL in `flink/sql/`. Skill [`.cursor/skills/confluent-streaming-agents/SKILL.md`](.cursor/skills/confluent-streaming-agents/SKILL.md) is planning + illustrative DDL only (“future, version-controlled”). Repo-local Python under `agents/` is a **separate** discovery/implementation pipeline, **not** Confluent Streaming Agents. [BACKLOG.md](BACKLOG.md) item still open. |
| **Lightning Tables** | **Not enabled.** Flink Materialized Table ≠ Lightning Table. Lightning Tables are a separate Console/API enablement on a topic for low-latency SQL ([Confluent docs](https://docs.confluent.io/cloud/current/lightning-tables/overview.html)). No Terraform, SQL, CLI, or Actions evidence that Lightning Tables were turned on for `detroit.transit.enriched.vehicle_positions`. The materialized-table topic is a *candidate* backing topic if/when Lightning is enabled. |
| **Honest form answer** | Neither Streaming Agents nor Lightning Tables are in the product path yet. Current path: DDOT poller → Kafka → Flink Materialized Table join → enriched topic. |

---

## 4. Connector(s) used

| | |
| --- | --- |
| **Status** | **ready** to describe (with one caveat) |
| **Confluent managed connectors** | **None.** `terraform/` has **no** `confluent_connector` / datagen resources. Live ingest is custom producers, not Kafka Connect. |
| **What actually feeds Kafka** | 1) **DDOT GTFS-RT poller** — [`ingest/ddot_gtfsrt/`](ingest/ddot_gtfsrt/) → `detroit.transit.raw.vehicle_positions` (+ alerts when enabled). Topics/URLs: [`ingest/ddot_gtfsrt/ddot_gtfsrt/topics.py`](ingest/ddot_gtfsrt/ddot_gtfsrt/topics.py). Live wiring: [`.github/workflows/ingest-pollers.yml`](.github/workflows/ingest-pollers.yml) (PR #52; CYCLELOG vehicles=38). 2) **GTFS dim publisher** — [`tools/dimensions/publish_gtfs_dims.py`](tools/dimensions/publish_gtfs_dims.py) → compacted `detroit.transit.dim.gtfs_routes` / `detroit.transit.dim.gtfs_stops` (published in Flink deploy run). |
| **Not on the live Kafka spine** | Open311 poller ([`ingest/open311/`](ingest/open311/)) — file sink only; provisional topic not in Terraform. |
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
| **Status** | **missing** |
| **What exists** | Nothing. No `ui/` / `app/` / `frontend/` / `web/` tree. [BACKLOG.md](BACKLOG.md) item 6 (one-screen UI scaffold) still open. **No** screenshot image files in the repo. |
| **Planned product surface** | [PLAN.md](PLAN.md) C6 — live map, current-state board, opportunity feed, prompt bar (not built). |

Cannot satisfy the form until a runnable UI exists and a public screenshot is captured/hosted.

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
| Public app screenshot URL | **none** |

---

## Scoreboard (form readiness)

| Field | Status |
| --- | --- |
| Public repo link | ready |
| Stream Lineage screenshot | missing |
| Streaming Agents / Lightning Tables | missing (neither shipped; Flink Materialized Table only) |
| Connector(s) | ready (custom pollers; zero managed Connect) |
| Flink query paste | ready |
| Schema paste | ready (from §5 DDL; 02b stale) |
| App screenshot | missing |
| Business-problem paragraph | missing — Blake HUMAN |

Next actions for every non-ready field: [BACKLOG.md](BACKLOG.md) (ordered by deadline risk).
