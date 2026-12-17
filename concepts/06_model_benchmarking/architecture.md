# Model benchmarking architecture

## Benchmark execution

```mermaid
flowchart TD
    A[Versioned dataset] --> B[Common case prefix]
    C[Frozen configuration and call limits] --> B
    B --> D[Render versioned task prompt]
    D --> E{Explicit live opt-in?}
    E -->|No| F[Offline response fixtures]
    E -->|Yes| G[Bounded OpenAI adapter]
    F --> H[One outcome per attempt]
    G --> H
    H --> I[Score and retain attempt]
    I --> J[Model and category summaries]
```

The runner schedules the same cases across models. The adapter interface separates execution from scoring. The mock clock represents a synthetic scenario. Actual local span duration measures runner work and will differ from the simulated model latency attribute.

## Golden dataset evaluation

```mermaid
flowchart LR
    A[Case] --> B[Instruction to adapter]
    A --> C[Reference and criteria to evaluator]
    B --> D{Execution outcome}
    D -->|Failed or missing| E[Zero with reason]
    D -->|Response| F[Parse JSON and check contract]
    C --> F
    F --> G[Binary score and reason]
    G --> H[All expected cases]
    E --> H
```

Keep the reference separate from prompts. Require exact supporting identifiers for reasoning, so plausible prose alone cannot pass. Incorrect non-empty responses count as completed. Include usage from every priced execution.

## Comparison and selection

```mermaid
flowchart TD
    A[Per-model metrics] --> B[Require comparable complete metrics]
    B --> C[Find non-dominated candidates]
    B --> D[Apply quality, reliability, latency and cost limits]
    D --> E{Any eligible?}
    E -->|No| F[Report no selection]
    E -->|Yes| G[Minimize mean cost then model ID]
    C --> H[Decision report]
    G --> H
    F --> H
```

The frontier is descriptive. A low-cost model can be undominated while failing a minimum task success requirement. A missing price cannot establish eligibility.

## Integration with previous phases

```mermaid
flowchart LR
    A[Phase 0 settings] --> B[Optional live adapter]
    C[Phase 5 prompt and renderer] --> D[Benchmark attempt]
    B --> D
    D --> E[Phase 2 usage event]
    E --> F[Phase 3 pricing and cost]
    D --> G[Phase 4 latency record]
    D --> H[Deterministic evaluation]
    F --> I[Phase 1 OpenTelemetry span]
    G --> I
    H --> I
    I --> J[In-memory exporter]
```

The attempt links the model, dataset version, prompt version, evaluation result, token counts, cost availability and latency source. The full report retains responses. Spans exclude raw inputs and outputs. Standard GenAI keys carry model, prompt name and usage. Application-specific fields use the app namespace. Run identity belongs on spans and protected reports. Use bounded category and outcome labels for any future aggregate metrics.
