# Phase 2 — Token monitoring

## What is the concept?

Token monitoring records input and output consumption for each model execution, then groups those observations by request, tenant and model. A token is a model-specific unit of text or other encoded input.

## Why is it required?

One user request can trigger several generations. A retry may consume tokens even if the user sees only the final answer. Counting successful requests alone hides this work. Attribution also helps distinguish a growing tenant workload from larger prompts per call.

## How does it work?

- **Input** includes the instructions and context supplied to the model. **Cached input** is the subset served from a cache.
- **Output** covers generated tokens. In this normalized schema **reasoning tokens** are a subset of output. Check each provider's definitions before mapping its fields.
- **Total** is input plus output. For attempt a2, 200 input and 60 output already include 80 cached and 15 reasoning tokens. The total is 260.
- **Unknown** means neither a complete usage report nor a defensible estimate is available. Missing counts remain null. A measured zero remains zero.

### Estimation and provider reports

Before a call, round the character count up to groups of four. This deterministic approximation can drift considerably for code, multilingual text or structured messages. In production use the model's compatible tokenizer, include message framing and tool schemas, and reserve space for the expected maximum output within the context window.

The preflight estimate appears only on the span. Prefer reported counts when available. If a complete response lacks a usage report, estimate both sides and tag the event as estimated. Never add the preflight estimate to the final usage. All provider reports here are simulated.

## Architecture and workflow

Each application request owns one trace. Each model attempt creates a child span and a separate immutable event with a UUID and UTC timestamp. Request IDs are assumed globally unique. Assign tenant identity from authenticated context and retain it through retries. The demo uses fixed synthetic tenant names.

A redelivery reuses its event ID. A retry gets a fresh attempt ID and event ID, even for identical inputs. See the [three architecture diagrams](architecture.md).

## Implementation

From the repository root with Python 3.12, run the following commands. Reuse the Phase 0 environment if installed.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m concepts.02_token_monitoring.demo
python -m pytest -q
```

To refresh the [recorded JSON](sample_output.json), run

```sh
python -m concepts.02_token_monitoring.demo > concepts/02_token_monitoring/sample_output.json
```

The workload is fixed. Event IDs, trace IDs and UTC timestamps change each run. Live settings are ignored.

### Reading the sample

| Request | Tenant | What happened | Known tokens |
| --- | --- | --- | ---: |
| r1 | alpha | Rewrite (50) and answer (260). The rewrite event arrived twice. | 310 |
| r2 | beta | Invalid extraction (90), retry (110), estimated summary (120) | 320 |
| r3 | alpha | Interrupted stream without final usage | unknown |

Match each entry in `calls` to `llm_spans` by attempt ID. The standard keys are `gen_ai.request.model`, `gen_ai.usage.input_tokens` and `gen_ai.usage.output_tokens`. Custom `app.*` attributes distinguish estimates, operations and attempts. The interrupted span still has a preflight estimate but omits both usage attributes.

The same events are grouped in three views. Compare the totals across views without adding them together. The five known calls average 126 tokens, combining 510 simulated provider tokens and 120 estimated tokens. The separate source groups allow reported-only analysis. Alpha and the large model each include the same unknown call.

## Production considerations

Streaming APIs may supply usage only in a final chunk. Avoid summing cumulative snapshots. If a disconnect loses the final report, keep usage unknown and reconcile later using provider records. A correction should replace the unresolved observation in derived totals. This collector does not process corrections.

Keep raw prompts, credentials, documents and response text out of events. Restrict tenant-level records to authorized readers. Use bounded metric dimensions such as model family and source. Request IDs, trace IDs and unbounded tenant IDs create too many time series.

## Trade-offs

The in-memory dictionary retains every event until process exit. Deduplication is local, first delivery wins, and reports rescan the stored events. There is no persistence, concurrency control or cross-worker coordination. The exercise implements neither pricing nor quota enforcement.

## Interview questions

[Ten questions with answers](interview_questions.md) cover normalization, retries, streaming and distributed collection.

## Key takeaways

Count executions once, preserve provenance and publish unknown counts alongside every subtotal. Trace spans explain why calls occurred. Usage events support aggregation independently of trace sampling.
