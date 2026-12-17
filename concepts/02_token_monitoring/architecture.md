# Token monitoring architecture

## Token monitoring lifecycle

```mermaid
flowchart TD
    A[Estimate input] --> B[Start LLM span and execute attempt]
    B --> C{Final usage available?}
    C -->|Yes| D[Normalize reported counts]
    C -->|No| E{Complete response available?}
    E -->|Yes| F[Estimate input and output]
    E -->|No| G[Preserve unknown usage]
    D --> H[Attach source and available counts to span]
    F --> H
    G --> H
    H --> I[Emit usage event]
    I --> J{Event ID seen?}
    J -->|Yes| K[Count duplicate]
    J -->|No| L[Store and aggregate]
```

The demo uses Phase 1's isolated provider and an in-memory span exporter. The collector reads events directly, so sampling a trace out need not drop consumption records.

## Multi-call request aggregation

```mermaid
flowchart LR
    R[Request r2 from beta] --> A[a3 invalid extraction 90]
    A -->|Retry| B[a4 valid extraction 110]
    B --> C[a5 estimated summary 120]
    A --> D[Request total 320]
    B --> D
    C --> D
    D --> E[Beta subtotal 320]
```

The first execution consumed tokens despite producing invalid output. A retry is additional work. By contrast, the second delivery of r1's rewrite event creates neither a span nor a new chargeable observation.

## Enterprise usage metering architecture

Conceptual deployment only. No external services run in this exercise.

```mermaid
flowchart LR
    A[Application workers] --> B[Durable outbox]
    B --> C[Kafka usage topic]
    C --> D[Idempotent consumers]
    D --> E[(Persistent usage ledger)]
    E --> F[Request and tenant rollups]
    G[Provider reconciliation] --> E
    A --> H[OpenTelemetry Collector]
    H --> I[Trace backend]
    H --> J[Metrics backend]
```

Persist a stable event ID before publishing. Kafka consumers can see a delivery again after a crash. Use a unique event constraint and update rollups only for newly inserted rows within the same transaction, or rebuild rollups from the ledger. Commit offsets after durable writes. Track execution attempt identity separately to detect accidental regeneration of event IDs.

Partition for the ordering requirements of the workload and watch for large tenants creating hot partitions. Consumer lag, delayed provider reports and corrections make aggregates eventually consistent. Show a freshness watermark, monitor backlog and support replay. A crash between provider execution and local persistence may still require provider reconciliation.

OpenTelemetry counters can track input and output increments by bounded model family and source, plus a separate count of unknown calls. Emit increments once per accepted event. Every distinct label combination creates another metric series. Keep request IDs and trace IDs in trace or event fields and unbounded tenant IDs in access-controlled storage. Sampled traces and best-effort metrics cannot establish complete usage totals.
