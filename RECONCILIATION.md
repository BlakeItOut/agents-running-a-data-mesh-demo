# RECONCILIATION — declared vs actual (Confluent platform)

**Scope:** Read-only compare of Terraform / [BUDGET.md](BUDGET.md) (declared) against live Confluent Cloud (actual). **No infrastructure changes** in this pass.

**When:** 2026-12-12 (agent run). Live Kafka/Flink reads used the PR #52 in-runner credential pattern (`terraform-state` artifact → `scripts/ci/load_*_env_from_tfstate.py`; secrets masked, never printed or committed). Terraform plan + Cloud Management / Kafka REST via `.github/workflows/reconcile-confluent.yml` (Cloud API keys on the runner only). Green evidence: run [48992559015](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48992559015) / artifact `reconcile-confluent-48992559015`.

**Expected live IDs (task):** environment `env-n9y8kv`, cluster `lkc-81owqp7`, Flink pool `lfcp-mvx85ox`, admin SA `sa-kgmr6qm`, topics `detroit.transit.{raw.vehicle_positions,enriched.vehicle_positions,service_alerts,data_products}`.

**Verdict key:** `match` = live equals Terraform-managed config · `drift` = resource exists but managed attributes differ · `unplanned` = running / present but not in the declared Terraform set (or outside BUDGET #33 footprint when noted).

---

## Terraform plan (drift gate)

| Field | Value |
| --- | --- |
| Workflow | `reconcile-confluent` (plan only; never apply) |
| Evidence run | [48992559015](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48992559015) artifact `reconcile-confluent-48992559015` (also confirmed on [48992326106](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/actions/runs/48992326106)) |
| State source | private Actions artifact `terraform-state` (serial **40** at reconcile start) |
| Summary | **`Plan: 0 to add, 1 to change, 0 to destroy.`** |
| Zero drift? | **No** (`plan_rc=2`) |
| create | (none) |
| update | `confluent_kafka_topic.detroit_transit["detroit.transit.enriched.vehicle_positions"]` — `retention.ms`: `"-1"` → `"604800000"` |
| delete / replace | (none) |
| no-op | 17 other managed addresses |

This plan result independently confirms the Kafka REST **drift** on the enriched topic; all other Terraform-managed resources refreshed with no pending changes.

---

## Per-resource verdicts

### Environment `env-n9y8kv` (`confluent_environment.detroit_transit`)

| Attribute | Declared (Terraform) | Actual (Cloud REST) | Verdict |
| --- | --- | --- | --- |
| id | (computed) | `env-n9y8kv` | **match** |
| display_name | `detroit-transit-mesh` | `detroit-transit-mesh` | **match** |
| stream_governance.package | `ESSENTIALS` | `stream_governance_config.package=ESSENTIALS` | **match** |

**Evidence:** reconcile artifact `environment.json` (run 48992559015).

**BUDGET:** On-plan (A3 Essentials = $0 base).

---

### Kafka cluster `lkc-81owqp7` (`confluent_kafka_cluster.detroit_transit`)

| Attribute | Declared | Actual (Cloud REST) | Verdict |
| --- | --- | --- | --- |
| id | (computed) | `lkc-81owqp7` | **match** |
| display_name | `detroit-transit-cluster` | `detroit-transit-cluster` | **match** |
| cloud / region | `AWS` / `us-east-1` | `AWS` / `us-east-1` | **match** |
| availability | `SINGLE_ZONE` | `SINGLE_ZONE` | **match** |
| type | `standard {}` | `spec.config.kind=Standard` (`max_ecku=10`) | **match** |

**Evidence:** reconcile artifact `cluster.json`.

**BUDGET:** On-plan **A1** (Standard eCKU) + **A2** (network/storage). Primary continuous burn while the cluster exists.

---

### Flink compute pool `lfcp-mvx85ox` (`confluent_flink_compute_pool.detroit_transit`)

| Attribute | Declared | Actual (Cloud REST) | Verdict |
| --- | --- | --- | --- |
| id | (computed) | `lfcp-mvx85ox` | **match** |
| display_name | `detroit-transit-flink-pool` | `detroit-transit-flink-pool` | **match** |
| cloud / region | `AWS` / `us-east-1` | `AWS` / `us-east-1` | **match** |
| max_cfu | `5` | `5` | **match** |
| status | (computed) | `PROVISIONED`, `current_cfu=1` | **match** (pool attrs); note live CFU draw |

**Evidence:** reconcile artifact `flink-pool.json`. Flink Statements API (Flink API key from state) lists statements on this pool (see below).

**BUDGET:** Pool presence itself $0; **`current_cfu=1` means active CFU burn** (B1 and/or materialization-related). Enrich statement is `CREATE OR ALTER MATERIALIZED TABLE` (COMPLETED) — see Lightning / materialization note under Budget.

---

### Admin service account `sa-kgmr6qm` (`confluent_service_account.detroit_transit_admin`)

| Attribute | Declared | Actual (Cloud REST) | Verdict |
| --- | --- | --- | --- |
| id | (computed) | `sa-kgmr6qm` | **match** |
| display_name | `detroit-transit-cluster-admin` | `detroit-transit-cluster-admin` | **match** |
| role | `CloudClusterAdmin` on cluster | binding `rb-W8583G` in state | **match** (declared) |

**Evidence:** reconcile artifact `service-account.json`.

**BUDGET:** Not a separate billable line (IAM).

---

### Topics — four Detroit transit streams (PR #33 / BUDGET footprint)

Declared defaults (`var.topic_partitions=6`, `var.topic_config`: `retention.ms=604800000`, `segment.ms=86400000`, `cleanup.policy=delete`).

Live read: Kafka REST with cluster admin key from `terraform-state` (2026-12-12).

| Topic | Declared partitions | Live partitions | Declared retention.ms | Live retention.ms | Declared cleanup | Live cleanup | Verdict |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| `detroit.transit.raw.vehicle_positions` | 6 | 6 | 604800000 | 604800000 | delete | delete | **match** |
| `detroit.transit.enriched.vehicle_positions` | 6 | 6 | 604800000 | **-1** | delete | delete | **drift** |
| `detroit.transit.service_alerts` | 6 | 6 | 604800000 | 604800000 | delete | delete | **match** |
| `detroit.transit.data_products` | 6 | 6 | 604800000 | 604800000 | delete | delete | **match** |

**Evidence:** `/tmp`-local (runner) Kafka REST describes → captured in workflow as `artifacts/reconcile/topics.json`. Enriched topic retention was altered in the cloud (likely by Flink `CREATE OR ALTER MATERIALIZED TABLE` on that topic name).

---

### Topics — dimension topics (Terraform after #33; not in BUDGET #33 “four topics” wording)

Declared: `var.dim_topic_config` (`cleanup.policy=compact`, `retention.ms=-1`, `segment.ms=86400000`), partitions `6`.

| Topic | Live partitions | Live retention.ms | Live cleanup | Verdict vs current TF |
| --- | ---: | ---: | --- | --- |
| `detroit.transit.dim.gtfs_routes` | 6 | -1 | compact | **match** |
| `detroit.transit.dim.gtfs_stops` | 6 | -1 | compact | **match** |

**BUDGET note:** Present in current Terraform + live; **not** named in BUDGET.md’s “four Detroit-transit topics” footprint sentence. Storage impact small; flag as plan-doc gap (not unplanned infra vs current `.tf`).

---

### Topics — live but not in Terraform (**unplanned**)

| Topic | Live partitions | Live retention.ms | Live cleanup | Verdict |
| --- | ---: | ---: | --- | --- |
| `detroit_transit_dim_gtfs_routes_typed` | 1 | 604800000 | delete | **unplanned** |
| `detroit_transit_dim_gtfs_stops_typed` | 1 | 604800000 | delete | **unplanned** |
| `detroit_transit_raw_vehicle_positions_typed` | 1 | 604800000 | delete | **unplanned** |

**Evidence:** Kafka REST topic list on `lkc-81owqp7`. Created as Flink typed/changelog side effects; **not** in `terraform/topics.tf`.

---

### Flink statements (API-deployed; `enable_flink_tf_statements=false`)

Not Terraform resources by default. Live via Flink Statements API (pool `lfcp-mvx85ox`):

| Statement | Phase (live) | Notes |
| --- | --- | --- |
| `detroit-transit-dim-gtfs-routes` | COMPLETED | DDL |
| `detroit-transit-dim-gtfs-stops` | COMPLETED | DDL |
| `detroit-transit-dim-gtfs-routes-view` | COMPLETED | VIEW |
| `detroit-transit-dim-gtfs-stops-view` | COMPLETED | VIEW |
| `detroit-transit-raw-vehicle-positions` | COMPLETED | DDL |
| `detroit-transit-raw-vehicle-positions-view` | COMPLETED | VIEW |
| `detroit-transit-enriched-vehicle-positions` | COMPLETED | DDL |
| `detroit-transit-service-alerts-table` | COMPLETED | DDL |
| `detroit-transit-enrich-vehicle-positions` | COMPLETED | `sql_kind=CREATE_OR_ALTER_MATERIALIZED_TABLE` on `detroit.transit.enriched.vehicle_positions`; duration ~2.3s; ended `2026-12-12T14:41:38Z` |

**Verdict:** **unplanned** relative to Terraform resources (expected for Actions API deploy). **Budget-relevant:** materialization may charge Lightning Tables / CCU (**B3**) rather than continuous Flink INSERT CFU (**B1**). CYCLELOG / PR #67 recorded enrich as **RUNNING**; live phase is **COMPLETED** (materialized-table create finished) — documentation drift.

---

### Extra IAM (current Terraform; beyond PR #33 scaffold)

Present in state and `.tf` when `enable_flink_statements=true`:

| Resource | ID | Verdict vs current TF | vs BUDGET #33 wording |
| --- | --- | --- | --- |
| `confluent_service_account.flink_statements_runner[0]` | `sa-9w29p0y` | match (declared now) | beyond original #33 list |
| `confluent_service_account.flink_statement_manager[0]` | `sa-xrn2xjk` | match (declared now) | beyond original #33 list |
| Flink API key + role bindings | (sensitive / rb-*) | match (declared now) | beyond original #33 list |

---

## BUDGET.md reconciliation

**Envelope:** $400 credit through Sun Dec 13, 2026 11:59 PM PST. Ledger opening row still shows remaining **400** (no spend rows posted yet) — actual cloud burn is still occurring against credit even if the ledger is stale.

### Planned footprint (#33) vs actually running

| Planned (BUDGET / #33) | Actually running | Burn implication |
| --- | --- | --- |
| Environment + Essentials SG | Yes (`env-n9y8kv`) | A3 ≈ $0 |
| Standard Kafka `SINGLE_ZONE` AWS `us-east-1` | Yes (`lkc-81owqp7`) | **A1/A2 continuous** (~$0.75/eCKU-hour basis) |
| Flink pool `max_cfu=5` | Yes (`lfcp-mvx85ox`, max_cfu=5, **PROVISIONED**, `current_cfu=1`) | Pool $0; **live CFU draw ≈1** → B1/B3 burn clock |
| Four transit topics | Yes + **2 dim topics** (TF) + **3 typed topics** (not TF) | A2 storage; typed topics extra |
| Streaming Agents / Lightning (when used) | **Materialized table** on enriched topic (Lightning-class) | Map spend to **B3** (and/or amend plan); not a free B1 continuous INSERT |
| Managed connectors (C2 optional) | None observed in topic/connector inventory this pass | C2 unused |
| Teardown (T1) | Not done — billable footprint still up | Clock still running toward Sat/Sun checkpoints |

### Checkpoint context (Sat Dec 12 afternoon)

BUDGET path-to-zero expects **Sat noon** remaining ~$260 (cumulative burn ~$140) and **Sat night** ~$150. Without console billing actuals in this pass, treat **cluster uptime since Fri apply** as the dominant known burn (A1). Flink continuous CFU may be **lower** than B1 forecast if enrich is a completed materialization rather than a long-running INSERT — but materialization/CCU could debit **B3** instead. **Ledger gap:** no post-apply actuals logged → backlog item.

### Running resources not in the BUDGET #33 priced sentence

1. Dim topics `detroit.transit.dim.gtfs_*` (in current Terraform).
2. Typed topics `detroit_transit_*_typed` (**unplanned** / not in Terraform).
3. Flink IAM service accounts + API key (in current Terraform).
4. Flink statements / materialized table (API-deployed).

---

## Summary counts

| Verdict | Count (this pass) |
| --- | ---: |
| match | Environment (ESSENTIALS), Standard cluster SINGLE_ZONE AWS us-east-1, Flink pool max_cfu=5 PROVISIONED, admin SA, 3/4 stream topics, 2 dim topics (vs current TF) |
| drift | `detroit.transit.enriched.vehicle_positions` `retention.ms` (**terraform plan + Kafka REST**) |
| unplanned | 3 typed topics; Flink statements/materialized table (vs TF resources) |

**Terraform zero-drift:** **false** (`Plan: 0 to add, 1 to change, 0 to destroy.`).

Follow-ups for every discrepancy are listed in [BACKLOG.md](BACKLOG.md).
