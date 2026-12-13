# Agents Running a Data Mesh

**Autonomous agents transforming raw, stream-based data into a product-oriented, discoverable data mesh**

This repository equips Cursor / Grok Build agents with first-class Confluent tooling and a declarative Detroit-transit Confluent Cloud scaffold. Agents analyze streaming data and organize it into governed, discoverable data products — with verification against live cloud state, not apply-success alone.

## What's Inside

- **Detroit-transit Terraform scaffold** — environment, Kafka cluster, Flink compute pool, and topics (raw/enriched vehicle positions, service alerts, data products)
- **DDOT GTFS-Realtime poller** — keyless protobuf ingest for vehicles / trips / alerts with stdout, file, or Kafka sinks (`ingest/ddot_gtfsrt/`)
- **Confluent MCP + agent skills** — official `mcp-confluent` config, CLI/Terraform/Flink/Streaming Agents skills, vendored [pstack](https://github.com/cursor/plugins/tree/main/pstack) / poteto-mode (agent OS; see [STEERING.md](STEERING.md)), `verify-confluent`, and `verify-mesh-telemetry`
- **Bitol ODPS/ODCS data product standards** — manifests and contracts as the shared language for prompt-to-product ([data-products/](data-products/README.md))
- **Autonomous Agent Pipeline** (under `agents/`) that discovers, analyzes, refines, evaluates, and implements data products
- **Human-in-the-Loop Workflows** for refinement and approval at key decision points
- **Verification** — Terraform plan (declared) vs Confluent CLI/MCP (actual); see [VERIFICATION.md](VERIFICATION.md)

## DDOT GTFS-Realtime poller

Poll DDOT's public GTFS-RT feeds, decode protobuf, and emit normalized JSON for the Terraform topic names (`detroit.transit.raw.vehicle_positions`, `detroit.transit.service_alerts`). Works with a file/stdout sink before the cluster exists.

```bash
cd ingest/ddot_gtfsrt
python3 -m pip install -r requirements-dev.txt
python3 -m ddot_gtfsrt --once --sink stdout          # one-shot JSON Lines
python3 -m pytest                                    # fixture-based unit tests
```

Continuous file sink (default 30s interval) and Kafka wiring are documented in [ingest/ddot_gtfsrt/README.md](ingest/ddot_gtfsrt/README.md).

## Opportunity Scan UI

One screen ranks school clusters from live DDOT vehicle positions, portal schools, bus stops, and parcels. Claims stay **provisional** unless every cited input product is M3 or M4.

```bash
./ui/serve.sh
# http://127.0.0.1:8080/
```

Details: [docs/ui/OPPORTUNITY_SCAN.md](docs/ui/OPPORTUNITY_SCAN.md).

## Quick Start

### 1. Set Up Infrastructure

```bash
# Set up Confluent Cloud credentials
cp .env.example .env
# Edit .env with your Cloud API keys

# Deploy infrastructure — always review plan before apply
cd terraform
terraform init
terraform plan -out=tfplan
terraform apply tfplan
```

See [Terraform Setup Guide](docs/setup/TERRAFORM_GUIDE.md), [VERIFICATION.md](VERIFICATION.md), and `.cursor/skills/confluent-terraform`.

### Confluent MCP credentials (local agents)

This repo configures Confluent's official MCP server (`@confluentinc/mcp-confluent`) in [`.cursor/mcp.json`](.cursor/mcp.json), with a placeholder YAML at [`.cursor/mcp-confluent.yaml`](.cursor/mcp-confluent.yaml). **No real secrets are committed.**

1. Copy `.env.example` → `.env` and fill in your Cloud API key/secret, Kafka bootstrap/cluster keys, Schema Registry, and Flink endpoints (many values come from `terraform output -json` after apply).
2. Load them into your shell before starting Cursor / the agent session:
   ```bash
   set -a && source .env && set +a
   ```
3. Cursor starts the `confluent` MCP server via `npx -y @confluentinc/mcp-confluent --config .cursor/mcp-confluent.yaml`; the YAML interpolates `${CONFLUENT_CLOUD_API_KEY}`, `${BOOTSTRAP_SERVERS}`, `${FLINK_REST_ENDPOINT}`, and related vars from the environment.

Agent skills for CLI, Terraform, Flink SQL, Streaming Agents, pstack, and live verification live under [`.cursor/skills/`](.cursor/skills/). Use **`verify-confluent`** before claiming infrastructure work is done.

### 2. Run the Agent Pipeline

```bash
# Set up agent environment
cd agents
python3 -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows
pip install -r requirements.txt

# Configure agent credentials (from terraform outputs)
cp .env.example .env
# Edit agents/.env with Kafka and Claude API credentials

# Run the full pipeline
./venv/bin/python3 bootstrap.py
```

See [Agent Getting Started Guide](docs/agents/GETTING_STARTED.md) for detailed instructions.

### 3. Test in Dry-Run Mode

```bash
# Test without using Claude API or connecting to Kafka
./venv/bin/python3 bootstrap.py --dry-run
```

## Architecture

The system uses a multi-phase agent pipeline:

```
Raw Data (37 Topics)
  → Discovery Agent (finds patterns, domains)
  → Analysis Agent (proposes data products)
  → Refinement Agent (human-in-the-loop editing)
  → Evaluation Agents (scope/time/cost analysis)
  → Implementation Agent (generates Terraform, SQL, docs)
  → Monitoring (planned)
```

See [Architecture Documentation](docs/agents/ARCHITECTURE.md) for detailed flow diagrams.

## Documentation

### Getting Started
- [Terraform Setup Guide](docs/setup/TERRAFORM_GUIDE.md) - Deploy Confluent Cloud infrastructure
- [Environment Configuration](docs/setup/ENVIRONMENT_CONFIG.md) - Configure credentials and API keys
- [Agent Getting Started](docs/agents/GETTING_STARTED.md) - Run the agent pipeline

### Workflows
- [Human Refinement Workflow](docs/workflows/HUMAN_REFINEMENT.md) - Interactive refinement process
- [Evaluation Phase](docs/workflows/EVALUATION_PHASE.md) - "Shark Tank" evaluation layer

### Project Information
- [Vision and Status](docs/project/VISION_AND_STATUS.md) - Complete project vision and current progress
- [Architecture](docs/agents/ARCHITECTURE.md) - Technical architecture and flow diagrams
- [Data Products (ODPS/ODCS)](data-products/README.md) - Bitol standards, templates, and examples

### Historical
- [Initial Specification](docs/historical/INITIAL_SPEC.md) - Original project spec

## Key Features

### Realistic Data Environment
- 37 different Kafka topics using Confluent datagen connectors
- 12 domains: financial, e-commerce, gaming, fleet management, IoT, insurance, HR, security, and more
- Continuous data generation (configurable message rates)
- Full Schema Registry integration with Avro schemas

### Autonomous Agent Pipeline
- **Discovery**: Analyzes raw topics to find domains and patterns
- **Analysis**: Proposes valuable data products with clear use cases
- **Refinement**: Human-in-the-loop editing and approval
- **Evaluation**: Multi-agent "Shark Tank" analyzing scope, time, and cost
- **Implementation**: Generates production-ready Terraform, SQL, and documentation

### Production-Ready Outputs
- Terraform configurations for Kafka topics, schemas, and ACLs
- ksqlDB/Flink SQL queries for data transformations
- Complete documentation with architecture diagrams
- Git branches and pull requests for review

## Cost Considerations

- **Confluent Cloud**: Standard cluster costs ~$9-10/hour ($220-240/day if left running)
- **Claude API**: Varies by usage (Haiku for agents, Sonnet for complex tasks)
- **Recommendation**: Use terraform destroy when not actively demoing

See [Terraform Setup Guide](docs/setup/TERRAFORM_GUIDE.md) for cost optimization strategies.

## Requirements

- **Confluent Cloud Account** with payment method configured
- **Confluent Cloud API Keys** (organization-level, not cluster-specific)
- **Claude API Key** (Anthropic) or AWS Bedrock access
- **Terraform** >= 1.0
- **Python** 3.8+
- **gh CLI** (for PR creation)

## Contributing

This is a demonstration project showcasing agent-driven data mesh transformation. Contributions, feedback, and improvements are welcome!

## License

[MIT License](LICENSE) (or specify your license)

## Learn More

- [Complete Documentation Hub](docs/README.md)
- [Project Vision and Roadmap](docs/project/VISION_AND_STATUS.md)
- [Architecture Deep Dive](docs/agents/ARCHITECTURE.md)
