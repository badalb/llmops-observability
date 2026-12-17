# RAG tracing architecture

## Trace hierarchy

All four children share the root's trace ID. The arrows show parentage, independent of execution order.

```mermaid
flowchart TD
    R[rag_request] --> D[document_retrieval]
    R --> C[context_building]
    R --> G[llm_generation]
    R --> V[response_validation]
```

## Successful execution

```mermaid
sequenceDiagram
    participant CLI
    participant R as rag_request
    participant D as document_retrieval
    participant C as context_building
    participant G as llm_generation
    participant V as response_validation
    CLI->>R: Start fresh trace
    R->>D: Select top K
    D-->>R: Two passages
    R->>C: Join passages
    C-->>R: Context and size estimate
    R->>G: Simulate generation
    G-->>R: Synthetic answer
    R->>V: Count citation markers
    V-->>R: Passed
    R-->>CLI: Success and latency summary
```

## Failed execution

```mermaid
sequenceDiagram
    participant CLI
    participant R as rag_request
    participant D as document_retrieval
    participant C as context_building
    participant G as llm_generation
    CLI->>R: Start fresh trace
    R->>D: Select top K
    D-->>R: Two passages
    R->>C: Join passages
    C-->>R: Context and size estimate
    R->>G: Simulate generation
    G->>G: Record one exception and ERROR
    G-->>R: Raise GenerationError
    R->>R: Mark failed and skip validation
    R-->>CLI: Propagate error and close root with ERROR
    CLI->>CLI: Print failed summary
```

## Production telemetry architecture

Illustrative alternatives only. The local demo uses a synchronous console exporter. Tests substitute an in-memory exporter with a separate SDK provider per run.

```mermaid
flowchart LR
    A[RAG service] --> B[OpenTelemetry API and SDK]
    B -->|Batch OTLP| C[OpenTelemetry Collector]
    C -->|Filtered traces| J[Jaeger]
    C -->|Filtered traces| T[Grafana Tempo]
    T --> U[Grafana]
    C -.->|Optional mapped traces| L[LangSmith]
```

- **OpenTelemetry** supplies the instrumentation API and trace context. The SDK samples, processes and exports spans using the OpenTelemetry Protocol (OTLP) in this design.
- **Collector** centralizes filtering, batching and routing. Tail sampling needs related spans to reach the same sampling decision point, with memory reserved for pending traces.
- **Jaeger** provides distributed trace search and inspection for service-level debugging.
- **Grafana Tempo** stores traces for investigation in Grafana, where operators can correlate them with metrics and logs.
- **LangSmith** supports LLM workflow inspection and evaluation. Validate attribute mapping and privacy controls before routing selected traces there.

Choose destinations according to the investigation workflow. Sending every trace to several systems multiplies cost and retention obligations. Keep telemetry delivery off the request path and monitor queue saturation.
