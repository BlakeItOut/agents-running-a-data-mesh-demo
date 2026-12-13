# Detroit runtime state assertions

The [CEL catalog](rules.json) runs on every new record consumed from the two live Detroit topics. It reports violations without changing, blocking, or republishing either product. Kafka tombstones and Flink before-images/deletions are not asserted as vehicle state. This is per-record freshness, not a silence detector.

| Stream | Completeness and validity | Kafka timestamp minus payload timestamp |
| --- | --- | --- |
| Enriched positions | Nonblank vehicle ID; latitude, longitude and `event_ts`; Detroit service-area box `[42.20, 42.52]` latitude and `[-83.35, -82.88]` longitude. If any stop field is present, all four (`stop_id`, `stop_name`, `stop_lat`, `stop_lon`) are required and stop coordinates use the same box. An all-absent stop is valid because the enrichment is a left join. Optional speed `[0, 35]` m/s and bearing `[0, 360)` degrees. | `−30s` to `+5m`, inclusive |
| Route-window insights | Nonblank key, kind, signal and agent status (summary on `SUCCESS`); route ID; ordered, parseable window times; positive vehicle count, nonnegative distinct-stop count and optional mean speed `[0, 35]` m/s. Distinct stops can outnumber vehicles across a window. This aggregate does not carry individual positions or bearing. | `−30s` to `+10m` from `window_end` (UTC), inclusive |
| Alert insights (`alert\|…` keys) | Same common fields, plus alert header and parseable `window_start`; route/window-end/aggregate fields may be null. The producer uses UTC feed ingestion time, with GTFS feed Unix seconds as the fallback; neither is the alert's service-period start. | `−30s` to `+10m` from that timestamp, inclusive |

### Why a Kafka consumer

The installed Confluent provider (`2.96.0`) exposes `confluent_schema.ruleset`, but has no standalone `confluent_data_quality_rule`. [Schema Registry's CEL executors run in participating clients](https://docs.confluent.io/cloud/current/sr/fundamentals/data-contracts.html#limitations): the producers here are Flink jobs, which do not run those rules. The live pool rejected `$rowtime` on the enriched CDC source with a downstream projection. Its planner accepted `TO_CHANGELOG`, but the runtime rejected the job with `Could not instantiate a runtime implementation for built-in function 'TO_CHANGELOG'`. The failed experimental statements were removed; no change to the source topics or to the ops schema was retained.

This fallback uses the actual Kafka `Message.timestamp()` independently of the payload field, with the same CEL conditions on both topics. It runs outside Confluent, not in Schema Registry or as a broker produce gate. The Kafka group, client ID (which includes the CEL catalog hash) and stored offsets can be read back from Confluent. The enriched Avro decoder pins writer ID `100001` to the [PR #92](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/92) schema confirmed on this cluster. If the writer changes, add its verified `enriched-<id>.avsc` here; an unknown wire version is reported as `record.wire.decodable` rather than interpreted using the wrong schema. Insights decode JSON with or without the Confluent prefix.

### Ops and operation

`dataquality.topic.freshness_breached` routes to `feed`, and `dataquality.contract.validation_failed` to `contract`, via the existing [PR #76](https://github.com/BlakeItOut/agents-running-a-data-mesh-demo/pull/76) envelope on `detroit.transit.ops.events`. Events carry the rule (`payload.signal`), source topic/key, partition/offset, both timestamps and the reason. The ID is deterministic per source topic, partition, offset and rule. Delivery is at least once: source offsets advance only after Kafka acknowledges the ops batch, and consumers can deduplicate by `event_id`. The existing GitHub dispatcher does not subscribe directly to Kafka; this change adds the events it can act on through a backbone consumer, not a new dispatch policy.

With the Detroit Kafka connection variables exported (`KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_API_KEY`, `KAFKA_API_SECRET`), run a single supervised worker:

```bash
python3 -m pip install -r tools/data_quality/requirements.txt -r tools/verify/requirements.txt
python3 -m unittest discover -s tools/data_quality -v  # bounded dry run, no Kafka writes
python3 tools/data_quality/run.py run
```

In another terminal, with the connection variables plus `KAFKA_REST_ENDPOINT` and `KAFKA_CLUSTER_ID` from the existing Terraform outputs:

```bash
python3 tools/data_quality/run.py read-back   # Confluent REST: stable group, catalog version, offsets
python3 tools/data_quality/run.py read-event # read a recent violation from the Kafka backbone
```

The first subscription starts at the tail and commits that checkpoint even on idle topics; later starts resume the group's offsets. Keep the worker active through the demo and stop it before tearing down the cluster. There is no new Confluent resource or ongoing Flink compute; Kafka traffic uses [BUDGET.md](../../BUDGET.md) A2.
