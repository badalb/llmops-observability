# Latency monitoring architecture

## LLM request lifecycle

```mermaid
flowchart LR
    A[Request start] --> B[Retrieval]
    B --> C[Tool execution]
    C --> D[Context building]
    D --> E[LLM generation]
    E -->|Timeout in retry scenario| F[Backoff]
    F --> E
    E -->|Success| G[Validation]
    G --> H[Request completion]
```

The root covers all work and gaps. Each attempt gets its own identifier. A successful root can contain a timed-out child. In production compare provider queue time, network round trips and application preparation before attributing latency to inference.

## Streaming response timeline

```mermaid
sequenceDiagram
    participant Client
    participant Provider
    Client->>Provider: Invoke at 0 ms
    Provider-->>Client: Metadata chunk at 10 ms
    Provider-->>Client: First content at 40 ms
    Provider-->>Client: More content at 70 ms
    Provider-->>Client: Final content at 100 ms
    Provider-->>Client: Complete at 110 ms
```

The first chunk precedes visible content by 30 ms. A larger context can increase prefill latency. Prefix caching may reduce repeated work. Longer output increases decode time. Batching can improve aggregate throughput while increasing individual queue waits. Compare model routing options on equivalent workloads and track quality as well as latency.

## Sequential versus parallel retrieval

```mermaid
flowchart TD
    S[Sequential start] --> R[Retrieve 20 ms] --> T[Independent tool 15 ms] --> J[Ready at 35 ms]
    P[Parallel start] --> A[Retrieve 20 ms]
    P --> B[Independent tool 15 ms]
    A --> K[Join at 20 ms]
    B --> K
    J --> U[70 ms remaining work]
    K --> V[70 ms remaining work]
    U --> X[Total 105 ms]
    V --> Y[Total 90 ms]
```

Only independent branches can overlap. The faster tool has 5 ms of slack in this example. Speeding it up further leaves the critical path unchanged.

## Enterprise latency monitoring architecture

```mermaid
flowchart LR
    A[Application replicas] --> B[OpenTelemetry SDK]
    B --> C[Collector]
    C --> D[Trace storage]
    C --> E[Histogram backend]
    D --> F[Critical path investigation]
    E --> G[Merge compatible bucket counts]
    G --> H[Latency SLO dashboard and alerts]
```

The local implementation stops at in-memory SDK readers and exporters. A production pipeline must align units, boundaries, reporting windows and aggregation temporality. Convert cumulative counters to window deltas with reset handling before combining replicas. Bucket interpolation introduces uncertainty. For an SLO such as 95% of eligible requests succeeding within 180 ms, put a boundary at 180 ms and divide qualifying successes by eligible requests. Use a separate objective for first visible content. Sampled traces support diagnosis but can distort population statistics.

## Latency budget propagation

```mermaid
flowchart TD
    A[Request budget 180 ms] --> B[Observe elapsed time]
    B --> C[Compute remaining request time]
    C --> D[Compare with component allowance]
    D --> E[Record component overrun or slack]
    E --> F[Include retry and backoff time]
    F --> G[Report root overrun or slack]
```

The example performs retrospective checks. For real deadline propagation, pass remaining time or a protocol deadline across service boundaries. Account for transit and reserve time for validation and returning the response. Bound provider timeouts by the smaller of the component allowance and remaining request budget. A retry policy should consider whether another attempt and backoff can fit. The demo implements monitoring only.
