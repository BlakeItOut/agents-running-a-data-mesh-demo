# Detroit Open311

The keyless [Improve Detroit API](https://seeclickfix.com/open311/v2/507/requests.json)
feeds `detroit.civic.open311.requests`. The poller publishes one UTF-8 JSON
value per observed request version. The UTF-8 Kafka key is `service_request_id`.
The [ODPS manifest](open311.odps.yaml) binds the Kafka port to the
[ODCS v3.2.0 contract](open311.odcs.yaml).

This is a poll of a mutable feed, not a complete history. Detroit's endpoint
returned the same first page with or without a future `updated_after`
parameter, so the poller reads bounded pages and deduplicates locally.
`created` means first observed by this poller. Use `updated_datetime` as the
source version and tolerate replays on retries or checkpoint loss. The producer uses only
the public fields in the contract plus ingest metadata. Request bodies,
locations, and IDs are not printed in workflow evidence.

## Provision and run on Confluent Cloud

Target: `env-n9y8kv` / `lkc-81owqp7`. Terraform reuses the tracked Standard
cluster and stream-topic settings (six partitions, seven days of delete
retention, one-day segments). No new cluster, compute pool, connector, or
credentials. The existing Terraform workflow restores state on the runner.
Use its **Open311 scope**, not the full stack plan: the last recorded
[reconciliation](../../RECONCILIATION.md#terraform-plan-drift-gate) found
unrelated enriched-topic retention drift.

```bash
# On the reviewed ref containing this change (no merge required):
ref=cursor/open311-data-product-real-topic-3dc9
gh workflow run terraform.yml --ref "$ref" -f scope=open311 -f mode=plan
```

In the job summary, verify state was restored and the only managed action is
the new civic topic (`1 to add, 0 to change, 0 to destroy`), or a no-op if
already provisioned. The workflow rejects a missing state, another cluster,
or a plan that updates, replaces, destroys, or adds any other managed
resource. Before applying, confirm current account credit and headroom under
[BUDGET.md](../../BUDGET.md) lines A1/A2 (existing Kafka) and the $80
per-action cap. Charge Sunday proof traffic to the D1 demo allocation
within the submission window. Then run:

```bash
gh workflow run terraform.yml --ref "$ref" -f scope=open311 -f mode=apply
```

Apply regenerates and checks the scoped plan against the latest state before
applying that run's saved plan. Don't run other Terraform state writers
concurrently. Log the plan and actual spend in the PR and budget ledger.
Keep Cloud keys and Terraform state in the repository's runner path.

With the correct cluster selected in the Confluent CLI, confirm the topic and
its configuration, then manually run just Open311:

```bash
confluent kafka topic describe detroit.civic.open311.requests \
  --cluster lkc-81owqp7 --environment env-n9y8kv
gh workflow run ingest-pollers.yml --ref "$ref" -f run_ddot=false -f run_open311=true
```

Use the workflow's `open311_kafka_verified` count and
`open311_kafka_sample_shape` in the submission evidence. Verification reads
the exact offsets acknowledged by this poll, so retained messages from an
earlier run cannot satisfy it. Zero is valid for an incremental poll but is
not proof that records flowed. Scheduled runs skip Open311 until Terraform
state contains the topic. The Actions cache stores only the branch-scoped
checkpoint (public request IDs and timestamps), not credentials or payloads.
A cache miss starts a new bounded snapshot and may replay recent requests.

## Local verification

Create `detroit.civic.open311.requests` on a local Kafka broker with automatic
topic creation disabled. Use a fresh checkpoint for a first-observation test.
No SeeClickFix key is needed.

```bash
python3 -m pip install -r ingest/open311/requirements.txt
KAFKA_BOOTSTRAP_SERVERS=127.0.0.1:19092 \
  python3 -m ingest.open311 --once --sink kafka --verify-kafka \
  --max-pages 1 --page-size 25 --state-path /tmp/open311-demo-state.json
```

Run the same command again with the same checkpoint to exercise
deduplication. Use `--sink file` for local inspection without Kafka; its
checkpoint is separate.
