# Phase 1 — LLM tracing

## What is LLM tracing?

A **trace** connects the work performed for one request. A **span** describes one timed operation within that trace. In retrieval-augmented generation (RAG), retrieval and generation share a trace ID but have distinct span IDs. Each child stores the root's span ID as its parent.

## Why is it required?

A slow answer can come from a slow search, a large context or slow generation. Request duration alone cannot distinguish them. A trace shows where time went and which steps completed before a failure. It cannot establish factual accuracy.

## How does it work?

### Context propagation

The demo opens a fresh root with an empty OpenTelemetry context. Each nested `start_as_current_span` inherits the active root. Exiting a child restores the root, so the next stage becomes a sibling. Across process boundaries, inject and extract trace context in the transport headers. The retrieved text called “context” in RAG is separate from tracing context.

### LLM-specific telemetry attributes

| Span | Attributes | Meaning |
| --- | --- | --- |
| rag_request | `rag.request.id`, `rag.execution.mode`, `rag.request.status` | Random application ID, mock mode and final outcome |
| document_retrieval | `rag.retrieval.strategy`, `rag.retrieval.top_k`, `rag.retrieval.document_count` | Selection method, requested limit and actual count |
| context_building | `rag.context.characters`, `rag.context.estimated_tokens` | Joined length and ceiling of characters divided by four |
| llm_generation | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `rag.execution.mode` | Synthetic model, estimated context plus 12 simulated instruction tokens, eight output tokens on success or zero on failure |
| response_validation | `rag.validation.status`, `rag.validation.citation_count` | Mock check for citation markers |

The three `gen_ai.*` keys follow OpenTelemetry GenAI semantic conventions. All `rag.*` attributes and stage names are local choices. Token counts are simulated, unsuitable for billing.

## Architecture and workflow

- **Success** — Select two ranked passages, join them, simulate an answer and count citation markers. Five spans finish.
- **Failure** — Generation raises a controlled exception. Its span records one exception event. The root records the failed outcome and lets the exception escape with duplicate event recording disabled. Both spans become `ERROR`. Validation never starts.

See the [architecture diagrams](architecture.md) for both paths and a production deployment.

## Implementation

Run from the repository root with Python 3.12. Skip environment creation if already installed.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m concepts.01_llm_tracing.demo --scenario success
python -m concepts.01_llm_tracing.demo --scenario failure
python -m pytest -q
```

The demo always uses a fixed mock model, even with live settings. No API key is needed. The CLI handles the expected failure and exits normally so both runs can be captured as JSON. The pipeline itself re-raises the exception.

### Reading the sample

[Recorded output](sample_output.json) groups two CLI runs under `success` and `failure`. Spans appear in completion order. Start with the last span, whose parent is null, and match its ID against each child's parent. `UNSET` is the SDK default for normal completion. Read the root's application status for the explicit result.

The summary measures elapsed milliseconds around simulated sleeps. Scheduling and tracing overhead vary. The root includes work between children, including synchronous child export. Adding the root to its children would double-count time. The console shows event names only.

## Production considerations

Use a stable service identity, batch export and bounded queues. Monitor export drops. Preserve representative successes alongside slow and failed traces. Track aggregates separately from sampled traces.

### Security and privacy

Allowlist metadata at instrumentation time. Keep prompts, retrieved passages, generated answers and credentials out of telemetry. This exercise raises only a fixed synthetic error. Real SDK exceptions can contain request bodies, paths or secrets. Sanitize events and status descriptions before export, restrict access and expire stored traces.

## Trade-offs

Synchronous export makes the demonstration easy to inspect but increases request latency. More spans explain more boundaries at higher storage cost. Instrument decisions and remote operations first.

## Interview questions

[Ten questions and answers](interview_questions.md) cover fundamentals through incident diagnosis.

## Key takeaways

Use parent links to reconstruct execution, stage durations to locate delays and a single exception event to identify the source of a failed request.
