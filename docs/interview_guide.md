# Interview guide

## Phase 1 — LLM tracing

[Practice all ten questions](../concepts/01_llm_tracing/interview_questions.md).

For a design interview, sketch the request tree and explain how context crosses service boundaries. For an incident interview, use the [recorded traces](../concepts/01_llm_tracing/sample_output.json) to identify the failing operation, explain the missing validation span and distinguish error status from exception count. Finish with sampling, privacy and exporter failure trade-offs.

## Phase 2 — Token monitoring

[Practice ten token monitoring questions](../concepts/02_token_monitoring/interview_questions.md). Explain why replaying a delivery leaves a subtotal unchanged while executing a retry increases it. Then design for a missing stream trailer and a consumer crash after a database commit.

## Phase 3 — Cost monitoring

[Practice ten cost monitoring questions](../concepts/03_cost_monitoring/interview_questions.md). Walk through a cached request, replay a late event across a price change and explain how to reconcile a sampled dashboard with a durable ledger and provider invoice.

## Phase 4 — Latency monitoring

[Practice ten latency questions](../concepts/04_latency_monitoring/interview_questions.md). Explain why an early metadata chunk can coexist with slow visible content. Then reconstruct the critical path and design a fleet latency SLO using histogram buckets.

## Phase 5 — Prompt versioning

[Practice ten lifecycle questions](../concepts/05_prompt_versioning/interview_questions.md). Explain why an immutable artifact can have a mutable production alias. Walk through a concurrent promotion, stale canary routing and the trace evidence needed to verify rollback.

## Phase 6 — Model benchmarking

[Practice ten model comparison questions](../concepts/06_model_benchmarking/interview_questions.md). Explain why a model can be Pareto-optimal yet ineligible. Recalculate cost per successful task with failed calls included and discuss how missing prices affect a recommendation.

## Phase 7 — Continuous evaluation

[Practice ten evaluation questions](../concepts/07_continuous_evaluation/interview_questions.md). Reconcile an outage with perfect conditional quality and low coverage. Explain why changing the dataset invalidates direct deltas and how to correct high-risk sampling bias.

## Phase 8 — Quality regression detection

[Practice ten gate design questions](../concepts/08_quality_regression/interview_questions.md). Explain why a stable aggregate can hide a critical regression and determine the CI outcome when a confirmed quality violation coincides with unavailable cost.

## Phase 9 — Agent observability

[Practice ten agent questions](../concepts/09_agent_observability/interview_questions.md). Trace a child failure to its originating tool, explain how retry costs differ from duplicate telemetry, and distinguish a useful repeat from a no-progress loop.
