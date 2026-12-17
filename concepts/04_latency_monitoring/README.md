# Phase 4 — LLM latency monitoring

## What is the concept?

Latency monitoring measures how long a request takes, when useful content first arrives and where the remaining time goes. The end-to-end timer runs from application entry through validation. Model latency covers the LLM invocation within that interval. A browser can observe additional network, buffering and rendering delay.

## Why is it required?

A fast first response can still take seconds to finish. A slow first response can originate in retrieval before the model is even invoked. Compare end-to-end time, stage spans and streaming progress before choosing an optimization.

## How does it work?

### Clocks and boundaries

The recorder stores UTC start times for correlation and uses differences from Python's monotonic `perf_counter` for elapsed time. Wall clocks can jump. Never subtract monotonic readings from different hosts. The tracker exposes timestamps in milliseconds relative to invocation at 0. The first chunk may carry only metadata. The first non-empty text marks first content. Generation duration runs from invocation through final content. Completion includes any trailing protocol work.

### Prefill, decode and streaming

During prefill the model processes the input context. During decode it generates output incrementally. Client timings also include provider queueing, network and buffering. They cannot isolate GPU execution.

| Measurement | Interpretation |
| --- | --- |
| First-content latency | Invocation to first non-empty content |
| TTFT, time to first token | Invocation to first generated token, available here only for simulated token events |
| ITL, inter-token latency | Gaps between consecutive token events |
| Inter-chunk latency | Gaps between transport arrivals, including metadata |
| TPOT, time per output token | Mean post-first-token interval, (last − first) / (N − 1) |
| TPS, tokens per second | Post-first-token throughput, 1000 × (N − 1) / (last − first) for milliseconds |

A chunk can contain zero, one or many tokens. For chunks with a known output count, the two rate fields use content arrival boundaries as an approximation. They can be biased by buffering and tokens bundled in the first chunk. Only token-level events produce TTFT and ITL fields. For empty, single-token, missing-count or incomplete streams, rates are null. Interrupted streams retain first content, observed gaps and elapsed observation time without claiming successful completion.

### Percentiles and tail latency

Sort observations and take the value at one-based rank ceil(p × N / 100). P50 describes the middle observation under this nearest-rank convention. P95 and P99 reveal slower requests hidden by the mean. A singleton returns itself at every percentile. Empty summaries have zero counts and null timings. Small samples make high percentiles unstable.

Each request contributes one root observation. Operation and model views count individual attempts. Summaries include all observed statuses and separate success, failure, timeout and cancellation counts. Investigate fast failures separately when assessing user experience.

## Architecture and workflow

[Five diagrams](architecture.md) show the lifecycle, streaming timeline, overlap, telemetry pipeline and budget propagation. In the sequential case, retrieval takes 20 ms and the tool takes 15 ms. Running these independent operations together moves the join from 35 ms to 20 ms. The critical path follows the longer branch plus subsequent work. The root duration comes from its own boundaries.

A timed-out model attempt adds 30 ms and backoff adds 20 ms before the successful retry. Component limits apply per attempt. The 180 ms request limit includes all attempts and waits. Remaining budget is limit minus elapsed time. Negative values show overruns. Equality stays within budget. This monitor reports outcomes without cancelling or rejecting work.

## Implementation

Use the existing Python 3.12 environment, or run the setup commands from the repository root.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m concepts.04_latency_monitoring.demo
python -m concepts.04_latency_monitoring.demo --json > concepts/04_latency_monitoring/sample_output.json
python -m pytest -q
```

### Reading the recorded sample

The [full JSON](sample_output.json) contains two independent sections.

- `measured_local_mock` uses millisecond-scale sleeps. Local timings, UTC timestamps and trace IDs change each run. SDK spans include instrumentation overhead around the recorder interval. The histogram records the recorder duration.
- `synthetic` replays deterministic timelines without sleeping. The 100-request workload has 90 normal requests at 105 ms, six slow retrievals at 205 ms and four slow generations at 285 ms. The mean is 118.2 ms and P50/P95/P99 are 105/205/285 ms. Parallel, retry and streaming comparisons are separate examples.

The default command prints a shorter JSON summary. The full output adds individual records, histogram buckets, spans, model and operation distributions, and remaining budgets for each check.

### OpenTelemetry spans and histograms

Phase 1's isolated tracer provider exports spans to memory. The generation span uses `gen_ai.request.model` and `gen_ai.response.time_to_first_chunk` in seconds for the latter. All `app.*` keys are custom. The SDK stores span times in nanoseconds. The report converts elapsed times to milliseconds. The custom `app.operation.duration` histogram uses ms and a local in-memory metric reader. Its only labels are bounded operation names and execution statuses. Keep request IDs, trace IDs and tenant identifiers out of metric labels.

## Production considerations

Trace one slow request to find the critical path. Use compatible histogram buckets across replicas to estimate fleet percentiles. Add counts by bucket before estimating the quantile. Averaging local percentiles loses distribution shape and request volume. Choose buckets near latency objectives and check timeouts alongside slow successes.

## Trade-offs and known limitations

The synthetic timelines model concurrency and retries without running workers. The workload is illustrative and provides no provider benchmark. The recorder retains samples in memory. Streaming timing includes transport effects. This exercise has no live calls, remote exporters, distributed enforcement or load generator.

## Interview questions

[Ten questions with answers](interview_questions.md) cover measurement boundaries, tail latency and incident diagnosis.

## Key takeaways

Time the root independently. Distinguish first content from token timing. Compare tail latency with the critical path and inspect retry overhead before changing timeouts.
