# DDOT GTFS-Realtime poller

Polls Detroit Department of Transportation keyless GTFS-Realtime protobuf feeds, decodes entities, and emits normalized JSON records shaped for the Detroit transit Kafka topics declared in `terraform/topics.tf`.

| Feed | URL | Output topic |
| --- | --- | --- |
| vehicles | `https://www.myddotbus.com/gtfsrt/vehicles` | `detroit.transit.raw.vehicle_positions` |
| alerts | `https://www.myddotbus.com/gtfsrt/alerts` | `detroit.transit.service_alerts` |
| trips | `https://www.myddotbus.com/gtfsrt/trips` | `detroit.transit.raw.trip_updates` *(provisional; not in Terraform yet — file/stdout always; Kafka only with `--kafka-include-trip-updates`)* |

Default poll interval: **30 seconds**. Retries use exponential backoff with full jitter. A single feed outage does not stop the other feeds.

## Setup

```bash
cd ingest/ddot_gtfsrt
python3 -m pip install -r requirements-dev.txt
```

## Run (no Kafka required)

Stdout JSON Lines (one record per line):

```bash
python3 -m ddot_gtfsrt --once --sink stdout
```

Continuous poll every 30s to files under `./out/`:

```bash
python3 -m ddot_gtfsrt --sink file --output-dir out
```

Vehicles only, custom interval:

```bash
python3 -m ddot_gtfsrt --feeds vehicles --interval 30 --sink stdout
```

## Run against Confluent Cloud Kafka

Requires the cluster and topics from the Terraform scaffold (no secrets in the repo):

```bash
export KAFKA_BOOTSTRAP_SERVERS="pkc-....confluent.cloud:9092"
export KAFKA_API_KEY="..."
export KAFKA_API_SECRET="..."

python3 -m ddot_gtfsrt --sink kafka --feeds vehicles,alerts
```

## Tests

Unit tests use recorded sample protobuf fixtures under `tests/fixtures/` so they pass when the live feed is unreachable:

```bash
cd ingest/ddot_gtfsrt
python3 -m pytest
```

## Environment variables

| Variable | Purpose |
| --- | --- |
| `DDOT_POLL_INTERVAL` | Seconds between cycles (default `30`) |
| `DDOT_FEEDS` | Comma list: `vehicles,trips,alerts` |
| `DDOT_SINK` | `stdout` \| `file` \| `kafka` |
| `DDOT_OUTPUT_DIR` | File sink directory |
| `DDOT_HTTP_TIMEOUT` | Per-request timeout seconds |
| `DDOT_MAX_RETRIES` | Retries per feed poll |
| `KAFKA_BOOTSTRAP_SERVERS` / `BOOTSTRAP_SERVERS` | Kafka bootstrap |
| `KAFKA_API_KEY` / `KAFKA_API_SECRET` | Confluent Cloud SASL |
| `DDOT_KAFKA_INCLUDE_TRIP_UPDATES` | `true` to publish provisional trip topic |
