# Continuous evaluation architecture

## Continuous evaluation

```mermaid
flowchart LR
    A[Simulated trigger] --> B[Frozen evaluation configuration]
    B --> C[Offline orchestrator]
    D[Phase 6 golden dataset] --> C
    C --> E[Benchmark runner]
    E --> F[Run and category metrics]
    F --> G[Local history]
    G --> H[Descriptive analysis]
```

A single invocation replays a finite set of configurations. The store is the source of historical outcomes. Traces explain individual attempts.

## Evaluation orchestration

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant B as Phase 6 runner
    participant M as Mock adapter
    participant S as Result store
    O->>O: Verify fingerprint and freeze planned IDs
    O->>B: Execute selected prefix
    loop Each attempted example
        B->>M: Rendered task and generation settings
        M-->>B: Fictional outcome and usage
        B->>B: Score with deterministic evaluator
    end
    B-->>O: Attempts and aggregate metrics
    O->>O: Reconcile plan and classify run status
    O->>S: Publish complete snapshot of observed state
```

A zero-attempt stop bypasses the benchmark. A nonempty prefix preserves measured outcomes and leaves explicit unattempted placeholders.

## Evaluation result persistence

```mermaid
flowchart TD
    A[Run snapshot] --> B[Sorted JSON in temporary file]
    B --> C[Flush and sync file]
    C --> D{Create run ID link}
    D -->|Created| E[Immutable published file]
    D -->|Exists| F{Identical bytes?}
    F -->|Yes| G[Idempotent replay]
    F -->|No| H[Reject conflicting save]
```

The temporary file shares the destination filesystem. The final name appears only after the payload is written. Use durable object storage with conditional creation, a searchable index and recovery procedures for distributed execution.

## Historical evaluation analytics

```mermaid
flowchart TD
    A[Filter and sort history] --> B{Both completed?}
    B -->|No| C[Show coverage without deltas]
    B -->|Yes| D{Matching methods and planned cases?}
    D -->|No| E[Separate series]
    D -->|Yes| F[List application changes]
    F --> G[Compute available metric differences]
```

A comparison does not establish causality. Changes to the evaluator or reference set require a new baseline or a paired replay under both methods.

## Asynchronous production evaluation

```mermaid
flowchart LR
    A[Application] --> B[Return response]
    A --> C[Sampling decision]
    C --> D[Sanitized reference event]
    D --> E[Kafka evaluation topic]
    E --> F[Evaluation workers]
    F --> G[Durable result storage]
    F --> H[Human review queue]
    F --> I[Dead letter topic]
    G --> J[Coverage and quality dashboard]
```

This design is illustrative. Keep evaluation off the response path. Publish opaque references to approved, access-controlled artifacts. Workers should deduplicate using event and evaluator identity, persist before committing offsets, bound retries and track lag, expiry and unresolved events. Protect references and enforce retention even when evaluation is delayed.

## Production sampling

```mermaid
flowchart LR
    A[Request ID and category] --> B[Default or override rate]
    B --> C[Apply high-risk minimum]
    C --> D[Compare stable hash bucket to rate]
    D -->|Selected| E[Record inclusion probability]
    D -->|Skipped| F[Count population only]
```

The local simulation retains counts only. Use a secret-keyed hash in adversarial settings where users can choose identifiers. Weight observations by inclusion probability when estimating population metrics and account for categories with zero sampling probability.

## Integration with previous phases

```mermaid
flowchart TD
    A[Phase 7 run] --> B[Phase 6 runner and evaluator]
    C[Phase 5 prompt contract] --> B
    B --> D[Phase 2 token events]
    D --> E[Phase 3 illustrative costs]
    B --> F[Phase 4 latency summaries]
    E --> G[Evaluation history]
    F --> G
    B --> G
    A --> H[Phase 1 OpenTelemetry]
    B --> H
```

The run span owns execution, aggregation and persistence spans. Benchmark attempts sit under execution. The root records the run ID, trigger, dataset, evaluator, model, prompt, planned count, coverage, task success and status. Phase 7 always selects the mock adapter regardless of live settings.
