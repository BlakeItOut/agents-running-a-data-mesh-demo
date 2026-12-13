-- detroit-transit-create-llm-model
-- Built-in Confluent system model. No customer LLM API key.
CREATE MODEL IF NOT EXISTS detroit_transit_llm
INPUT (prompt STRING)
OUTPUT (response STRING)
WITH (
  'provider' = 'CONFLUENT',
  'task' = 'text_generation',
  'confluent.model' = 'amazon.nova-micro'
);
