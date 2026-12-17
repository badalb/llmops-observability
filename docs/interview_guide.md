# Interview guide

## Phase 1 — LLM tracing

[Practice all ten questions](../concepts/01_llm_tracing/interview_questions.md).

For a design interview, sketch the request tree and explain how context crosses service boundaries. For an incident interview, use the [recorded traces](../concepts/01_llm_tracing/sample_output.json) to identify the failing operation, explain the missing validation span and distinguish error status from exception count. Finish with sampling, privacy and exporter failure trade-offs.

## Phase 2 — Token monitoring

[Practice ten token monitoring questions](../concepts/02_token_monitoring/interview_questions.md). Explain why replaying a delivery leaves a subtotal unchanged while executing a retry increases it. Then design for a missing stream trailer and a consumer crash after a database commit.

## Phase 3 — Cost monitoring

[Practice ten cost monitoring questions](../concepts/03_cost_monitoring/interview_questions.md). Walk through a cached request, replay a late event across a price change and explain how to reconcile a sampled dashboard with a durable ledger and provider invoice.
