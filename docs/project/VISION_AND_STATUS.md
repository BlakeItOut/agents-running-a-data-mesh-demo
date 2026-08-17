# Agents Running a Data Mesh Demo - Vision & Status

## THE END VISION

**The Story:** Autonomous agents transform a chaotic data swamp into an organized, governed data mesh - with strategic human oversight.

**The Demo Journey:**
1. **START:** 37 unorganized data streams across 12 domains (raw chaos)
2. **DISCOVER:** Agents autonomously analyze infrastructure, usage, and metrics
3. **PROPOSE:** Agents suggest data products based on patterns and domain knowledge
4. **EVALUATE:** Specialist agents assess scope, timeline, and cost
5. **DECIDE:** Humans approve/reject proposals at strategic checkpoints
6. **IMPLEMENT:** Agents generate code, configurations, and documentation
7. **END RESULT:** Well-organized, discoverable data mesh with governance

---

## WHAT EXISTS NOW (Phases 1-4 implemented)

The original Phase 1 infrastructure work is complete, and Phases 2-4 of the agent pipeline are in `main`. Documentation had fallen behind the code: Learning, evaluation, solution, and implementation agents all exist and are wired into `agents/bootstrap.py`.

### Infrastructure (Terraform)

- 1 Confluent Cloud environment with Stream Governance
- 1 Standard Kafka cluster (multi-zone, RBAC-enabled)
- **37 Kafka topics** across **12 domains**:
  - Financial (4): campaign_finance, credit_cards, stock_trades, transactions
  - E-commerce (9): inventory, orders, product, purchases, ratings, shoes, stores, etc.
  - Pizza Delivery (3): pizza_orders, pizza_orders_cancelled, pizza_orders_completed
  - Web Analytics (4): clickstream, clickstream_codes, clickstream_users, pageviews
  - Gaming (3): gaming_games, gaming_players, gaming_player_activity
  - Insurance (3): insurance_customers, insurance_offers, insurance_customer_activity
  - Fleet Management (3): fleet_mgmt_location, fleet_mgmt_sensors, fleet_mgmt_description
  - HR/Payroll (3): payroll_employee, payroll_employee_location, payroll_bonus
  - Security/Logging (2): siem_logs, syslog_logs
  - IoT (1): device_information
  - Users (1): users
- Schema Registry with Avro schemas for all topics
- 37 Datagen connectors (continuous data generation at 1 msg/sec)
- 38 Service Accounts (1 admin + 37 connector-specific)
- RBAC model following principle of least privilege
- **11 agent state topics** with matching Avro schemas:
  - Monitoring: `agent-state-deployment`, `agent-state-usage`, `agent-state-metrics`, `agent-state-current`
  - Ideation: `agent-state-raw-ideas`
  - Evaluation: `agent-state-scope-challenges`, `agent-state-time-challenges`, `agent-state-cost-challenges`, `agent-state-decisions`
  - Execution: `agent-state-solutions`, `agent-state-implementations`
- **Cost:** ~$9-10/hour or ~$220-240/day (can be destroyed when not in use)
- **Deployment Time:** 15-20 minutes

### Agent Pipeline (end-to-end)

`python bootstrap.py` runs the full pipeline by default. Use `--skip-learning`, `--skip-evaluation`, or `--skip-solution` to stop earlier. `--interactive` adds human checkpoints. `--dry-run` writes JSON to `agents/dry-run-output/` instead of Kafka.

```
Monitoring → Current State → Learning → Human Refine
  → Scope / Time / Cost → Decision → Human Approval
  → Solution → Human Solution Approval → Implementation → PR
```

#### Monitoring Layer

| Agent | File | Status | Notes |
|-------|------|--------|-------|
| Deployment | `agents/monitoring/deployment.py` | Working | Discovers topics/schemas/connectors via Confluent Cloud MCP. Dry-run uses synthetic data. Cluster/environment IDs are still hardcoded fallbacks. |
| Usage | `agents/monitoring/usage.py` | Working (synthetic) | Simulates consumer groups, hot topics, and idle topics. Not yet wired to Confluent Cloud Metrics API. |
| Metrics | `agents/monitoring/metrics.py` | Working (synthetic) | Simulates throughput, latency, error rate, lag, storage. Not yet wired to Metrics API. |

#### Ideation Layer

| Agent | File | Status | Notes |
|-------|------|--------|-------|
| Current State | `agents/ideation/current_state.py` | Working | Claude synthesizes the three monitoring states into a human-readable summary. |
| Learning | `agents/ideation/learning.py` | Working | Proposes data products from current state; publishes to `agent-state-raw-ideas`. |
| Human Refinement | `agents/human_refinement.py` | Working | CLI to approve / reject / edit / skip ideas. |

#### Evaluation Layer ("Shark Tank")

| Agent | File | Status | Notes |
|-------|------|--------|-------|
| Scope | `agents/evaluation/scope.py` | Working | Complexity and scope-creep challenge. |
| Time | `agents/evaluation/time.py` | Working | Timeline / schedule-risk challenge. |
| Cost | `agents/evaluation/cost.py` | Working | Budget / ROI challenge. |
| Decision | `agents/evaluation/decision.py` | Working | Synthesizes the three challenges into a recommendation. |
| Human Approval | `agents/human_approval.py` | Working | Approve / reject / defer. **Edit is still a stub.** |

#### Solution & Implementation Layer

| Agent | File | Status | Notes |
|-------|------|--------|-------|
| Solution | `agents/solution/solution.py` | Working | Designs processing engine, topics, schemas, queries, governance. |
| Human Solution Approval | `agents/human_solution_approval.py` | Working | Approve / reject solution designs. |
| Implementation | `agents/implementation/implementation.py` | Working | Prefers Claude Code CLI to write Terraform, SQL, and docs, then opens a GitHub PR. Falls back to a simpler generator if the CLI is missing. |

**Proof the implementation path works:** [PR #30](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/30) (open, unreviewed) is an agent-generated Real-Time Gaming Intelligence Platform data product (`terraform/data-products/`, `queries/`, `docs/data-products/`).

#### Orchestration & Shared Code

- `agents/bootstrap.py` — full pipeline orchestrator
- `agents/common/` — Kafka/Avro, Claude (Anthropic or Bedrock), schema loading, JSON repair, interactive CLI helpers
- `agents/schemas/` — 11 Avro schemas
- `agents/update_env_from_terraform.py` — copies Terraform outputs into `agents/.env` (uses the correct output names)

### What is *not* done yet

- **Feedback loop:** merged data-product PRs are not automatically re-observed by monitoring agents
- **Real usage/metrics:** Usage and Metrics agents still emit canned data
- **Human edit on decision approval:** `[e] Edit` prints a warning and does nothing
- **Tests / LICENSE:** no test suite; README claims MIT but there is no `LICENSE` file
- **Web UI / recorded demo / data catalog integration:** still future work
- **`feat/discovery-agent` branch:** never merged; superseded by the monitoring + learning pipeline on `main`

---

## KNOWN GAPS (worth fixing before the next demo)

These are concrete issues found while reconciling docs with code:

1. **Open generated PR is sitting idle:** [PR #30](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/30) has no review comments. Decide whether to merge it as a sample product or close it to keep `main` clean.
2. **Human approval `[e] Edit` is a stub** in `agents/human_approval.py`.
3. **Usage and Metrics remain synthetic** — fine for a demo narrative, misleading if presented as live telemetry.
4. **Feedback loop is not wired** — applying a generated data product does not feed back into monitoring/current state.
5. **No tests and no LICENSE file.**

Fixed while reconciling this status (this change set):
- `scripts/setup-agents-env.sh` now reads `cluster_admin_api_key` / `cluster_admin_api_secret` / `kafka_cluster_id`.
- Implementation Agent prompt now references `confluent_environment.data_mesh_env`.
- Deployment Agent reads `KAFKA_CLUSTER_ID` / `KAFKA_ENVIRONMENT_ID` instead of hardcoded IDs.
- Stale Phase-1 "next steps" and broken `docs/architecture/agent-flow.md` links updated.

---

## FINAL DEMO FLOW (8-minute presentation)

### Act 1: The Problem (30 seconds)
**Show Confluent Cloud UI with 37 chaotic, unorganized topics**

> *"This is every organization's data infrastructure - a mess. 37 different data streams across 12 domains with no organization, no governance, no discoverability. Just raw data flowing."*

### Act 2: The Discovery (2 minutes) - WORKING

```bash
cd agents && python bootstrap.py --interactive --pause
```

Or dry-run without Kafka:

```bash
cd agents && python bootstrap.py --dry-run --interactive --pause
```

**Demonstrate:**
- Agents discovering infrastructure in real-time
- Claude synthesizing insights from three monitoring sources
- Aggregated current state with observations

**Talking points:**
- "The Deployment Agent discovered all 37 topics and organized them into 12 domains"
- "The Usage Agent identified high-traffic topics and idle resources"
- "The Metrics Agent detected consumer lag and performance issues"
- "Claude synthesized all this into actionable insights"

### Act 3: The Intelligence (3 minutes) - WORKING

**Show:**
- Learning Agent generating data product proposals
- Human refinement of a raw idea
- Evaluation agents challenging with scope/time/cost analysis
- Decision Agent synthesizing a recommendation
- Human go/no-go

**Talking points:**
- "Agents propose, humans decide"
- "Strategic checkpoints, not micromanagement"
- "AI evaluates trade-offs humans care about"

### Act 4: The Transformation (2 minutes) - WORKING

**Show:**
- Solution Agent designing implementation
- Implementation Agent generating Terraform, SQL, and docs
- Pull request created automatically (see PR #30 as a recorded example)

**Talking points:**
- "From approval to pull request in seconds"
- "Agents write the code, humans review"
- "Infrastructure as code, generated by AI"

### Act 5: The Result (30 seconds) - PARTIAL

**Today you can show:** generated Terraform/SQL/docs and the open PR.

**Still missing for a clean punchline:** applying the data-product Terraform, seeing new topics in Confluent Cloud, and having monitoring agents observe the new products (feedback loop).

The Punchline:
> *"From chaos to mesh in minutes, not months - with AI agents doing the heavy lifting and humans making the strategic decisions."*

---

## KEY DEMO MESSAGES

### For Technical Audience:

**Architecture:**
- Multi-agent orchestration with event-driven architecture
- Human-in-the-loop at strategic decision points (not every step)
- Claude AI for intelligent synthesis and reasoning
- MCP integration with Confluent Cloud
- Real infrastructure, not mocked demos (dry-run available when Kafka is down)

**Technical Innovation:**
- Kafka topics as agent communication layer
- Avro schemas for structured agent state
- Dry-run mode for development without infrastructure
- Modular agent design (monitoring, ideation, evaluation, execution)
- Claude Code CLI used by the Implementation Agent to write real files and open PRs

### For Business Audience:

**Value Proposition:**
- Autonomous data governance at scale
- Minutes instead of months to organize data
- Usage-driven organization, not top-down mandates
- Reduces manual toil by 90%+
- Continuous improvement, not one-time project (feedback loop still to be wired)

**ROI:**
- Faster time to data products
- Reduced data engineering burden
- Improved data discoverability
- Lower maintenance overhead
- Scales with data growth

### Universal Messages:

1. **Agents automate the toil, humans provide the judgment**
2. **From reactive to proactive data management**
3. **AI-native approach to data governance**
4. **Built on production infrastructure (Confluent Cloud)**
5. **Open architecture, extensible for any use case**

---

## CURRENT STATUS

| Component | Status | File/Location | Notes |
|-----------|--------|---------------|-------|
| **Infrastructure** | | | |
| Terraform Configuration | Complete | `terraform/` | 37 datagen topics + 11 agent-state topics |
| Confluent Cloud Cluster | Deployable | Cloud | Standard cluster, multi-zone; destroy when idle |
| Schema Registry | Deployable | Cloud | Datagen + agent-state Avro schemas |
| Datagen Connectors | Deployable | Cloud | 37 connectors |
| Agent State Topics | Complete | `terraform/agent-topics.tf` | 11 compacted topics |
| **Monitoring Layer** | | | |
| Deployment Agent | Complete | `agents/monitoring/deployment.py` | MCP; IDs from env vars |
| Usage Agent | Complete (synthetic) | `agents/monitoring/usage.py` | Metrics API not wired |
| Metrics Agent | Complete (synthetic) | `agents/monitoring/metrics.py` | Metrics API not wired |
| Current State | Complete | `agents/ideation/current_state.py` | Claude synthesis |
| Bootstrap Orchestrator | Complete | `agents/bootstrap.py` | Full pipeline, skip flags, interactive, pause |
| **Ideation Layer** | | | |
| Learning Agent | Complete | `agents/ideation/learning.py` | |
| Human Refinement | Complete | `agents/human_refinement.py` | CLI |
| **Evaluation Layer** | | | |
| Scope Agent | Complete | `agents/evaluation/scope.py` | |
| Time Agent | Complete | `agents/evaluation/time.py` | |
| Cost Agent | Complete | `agents/evaluation/cost.py` | |
| Decision Agent | Complete | `agents/evaluation/decision.py` | |
| Human Approval | Complete | `agents/human_approval.py` | Edit action not implemented |
| **Execution Layer** | | | |
| Solution Agent | Complete | `agents/solution/solution.py` | |
| Human Solution Approval | Complete | `agents/human_solution_approval.py` | |
| Implementation Agent | Complete | `agents/implementation/implementation.py` | Claude Code CLI + PR creation |
| Feedback Loop | Not started | — | Monitoring does not re-ingest deployed products |
| **Documentation** | | | |
| Agent Architecture | Complete | `docs/agents/ARCHITECTURE.md` | Mermaid diagram |
| Environment Setup | Complete | `docs/setup/ENVIRONMENT_CONFIG.md` | |
| Terraform Guide | Complete | `docs/setup/TERRAFORM_GUIDE.md` | |
| Getting Started | Needs upkeep | `docs/agents/GETTING_STARTED.md` | Pipeline exists; some examples still Phase-1-only |
| Demo Vision | This document | `docs/project/VISION_AND_STATUS.md` | |

---

## WHAT YOU CAN DEMO TODAY

**Working Demo (Phases 1-4):**
1. Show Confluent Cloud infrastructure (37 topics across 12 domains)
2. Run `python bootstrap.py --interactive --pause` (or `--dry-run`)
3. Approve one idea, watch evaluation, approve the decision and solution
4. Show generated Terraform / ksqlDB / docs and the resulting GitHub PR

**What This Proves:**
- Multi-agent orchestration works end-to-end
- Human checkpoints are in the loop
- Claude integration is functional
- MCP with Confluent Cloud is operational
- Agents can produce reviewable infrastructure-as-code

---

## NEXT STEPS

Prioritized by what unblocks a credible full demo, not by calendar time.

### Immediate (make the existing pipeline demoable)

1. **Review [PR #30](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/30)** — merge as a sample data product, or close it and keep `main` clean of generated artifacts (cleanup PR #25 preferred a clean tree for testing).
2. Confirm a dry-run interactive bootstrap still walks the full path on a fresh machine (`python bootstrap.py --dry-run --interactive`).
3. Decide whether generated data-product files belong on `main` after a successful demo.

### Short-term (complete the story)

1. Replace synthetic Usage/Metrics with Confluent Cloud Metrics API (or document clearly that they are demo fixtures).
2. Implement the missing **edit** action in `human_approval.py`.
3. Close the **feedback loop**: after a data-product PR is merged and applied, monitoring agents should see the new topics/connectors.
4. Add a LICENSE file if the project is meant to be MIT (README no longer claims a missing file).
5. Add at least a dry-run smoke path that can run without live Claude/Kafka credentials in CI.

### Medium-term (demo polish)

1. End-to-end demo script and recorded walkthrough
2. Validate generated Terraform against a live cluster once
3. Data catalog / Stream Governance presentation of the new products
4. Web UI for human checkpoints (CLI works; UI would present better)

### Longer-term (production-shaped features)

1. Real consumer-lag and cost telemetry
2. Agent performance dashboard
3. Multi-product batch runs without `--limit-one` demo constraints
4. Platform-agnostic adapters beyond Confluent MCP

---

## PRESENTATION NOTES

### Opening Hook:
*"What if your data infrastructure could organize itself? Not with rigid rules, but with intelligent agents that understand usage patterns, domain boundaries, and business value?"*

### Demo Setup:
- Pre-deploy Terraform (15 min before demo)
- Have Confluent Cloud UI open in browser
- Terminal ready in `agents/` directory
- Dry-run tested beforehand
- `gh` authenticated if you want a live PR from the Implementation Agent
- Claude Code CLI installed if you want the richer generator (otherwise fallback still produces files)

### Backup Plan:
- Dry-run mode works without Kafka
- PR #30 is a pre-generated example if live PR creation fails
- Screenshots of Confluent Cloud UI

### Q&A Prep:
- **Q:** "Why agents instead of traditional automation?"
  - **A:** "Agents can reason about trade-offs, not just execute rules"
- **Q:** "What about AI hallucinations?"
  - **A:** "That's why we have human checkpoints at every strategic decision"
- **Q:** "Can this work with other data platforms?"
  - **A:** "Yes. The agent pattern is platform-agnostic. We use MCP for Confluent, but the same approach works with Snowflake, Databricks, etc."
- **Q:** "Are the usage numbers real?"
  - **A:** "Infrastructure discovery is real. Usage and metrics are currently synthetic fixtures so the demo has a rich 'production-like' picture before any consumers exist."

---

**Last Updated:** 2026-08-17
**Status:** Phases 1-4 implemented on `main`; feedback loop and live metrics still open
**Demo Readiness:** Full pipeline runnable in dry-run or against Kafka; generated PR path proven; live apply + re-observe not wired
