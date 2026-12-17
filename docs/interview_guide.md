# Interview guide

## Phase 1 — LLM tracing

[Practice all ten questions](../concepts/01_llm_tracing/interview_questions.md).

For a design interview, sketch the request tree and explain how context crosses service boundaries. For an incident interview, use the [recorded traces](../concepts/01_llm_tracing/sample_output.json) to identify the failing operation, explain the missing validation span and distinguish error status from exception count. Finish with sampling, privacy and exporter failure trade-offs.
