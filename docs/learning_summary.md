# Learning summary

## Phase 1 — LLM tracing

The [RAG exercise](../concepts/01_llm_tracing/README.md) connects four stages through a shared trace ID and explicit parent links. Generation took the longest in the recorded success run. These timings reflect simulated work.

The failure trace has four spans. Retrieval and context building finish normally. Generation owns the only exception event and both generation and the root report errors. Validation is absent because generation raised before it could start.

The same instrumentation supports console inspection and isolated in-memory tests. Verify topology, attributes and event ownership independently of wall-clock speed.
