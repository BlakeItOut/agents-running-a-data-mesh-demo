# Detroit transit topics

Prove all four project topics exist on the live Kafka cluster.

## Sub-features

- `topic-list` returns the full topic inventory for the active cluster.
- `topic-raw` confirms `detroit.transit.raw.vehicle_positions`.
- `topic-enriched` confirms `detroit.transit.enriched.vehicle_positions`.
- `topic-alerts` confirms `detroit.transit.service_alerts`.
- `topic-products` confirms `detroit.transit.data_products`.
- `topic-describe` optional per-topic partition/config spot check.

## How to get to it (user POV)

- CLI: `confluent kafka topic list` after selecting environment and cluster.
- MCP: Kafka topic list/describe tools.

## Driving it with confluent-cli

Preconditions:

- Environment and cluster selected (`environment-cluster` feature).
- Cluster admin or equivalent read access.

- **List.** Run `confluent kafka topic list`. Exit `0`.
- **Assert set.** Stdout includes exactly these four Detroit topics (additional unrelated topics may exist in shared clusters — still require these four):
  - `detroit.transit.raw.vehicle_positions`
  - `detroit.transit.enriched.vehicle_positions`
  - `detroit.transit.service_alerts`
  - `detroit.transit.data_products`
- **Describe one.** Run `confluent kafka topic describe detroit.transit.raw.vehicle_positions`. Partitions match `var.topic_partitions` default (6) unless overridden.
- **Proof.** Save list output to `artifacts/verify-confluent/topics/list.txt`. Missing any of the four ⇒ feature failed.

## Gotchas

- Topic names in HCL alone are not proof.
- Consume/produce tests are optional and must use `--max-messages` limits; empty topics can still be "present."
