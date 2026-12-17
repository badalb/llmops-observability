# Cost monitoring architecture

## Token usage to cost calculation

```mermaid
flowchart TD
    A[Phase 2 usage event and provider] --> B{Event ID seen?}
    B -->|Yes| C[Return original record]
    B -->|No| D{Usage known?}
    D -->|No| E[Unknown]
    D -->|Yes| F{Applicable price?}
    F -->|No| G[Unpriced]
    F -->|Yes| H[Split regular and cached input]
    H --> I[Add output once and classify confidence]
    I --> J[Ledger]
    E --> J
    G --> J
    J --> K[Group within each currency]
```

Preserve the original event even when cost cannot be determined. The event ID identifies a delivery across replays. The attempt ID distinguishes executions of the same operation.

## Historical pricing resolution

```mermaid
flowchart LR
    A[Illustrative JSON catalog] --> B[Validate rates and unique versions]
    B --> C[Filter by provider and model]
    D[UTC execution time] --> E[Select latest effective rate at or before execution]
    C --> E
    E -->|Match| F[Retain currency and pricing version]
    E -->|No match| G[Unpriced for known usage]
```

For late Kafka deliveries, use execution time even after a rate change. Keep the effective instant inclusive and the next instant exclusive. In production retain immutable rate snapshots and post explicit correction entries when contracts change retroactively.

## Enterprise cost metering architecture

```mermaid
flowchart LR
    A[Application] --> B[Durable usage outbox]
    B --> C[Kafka usage events]
    C --> D[Idempotent pricing consumer]
    E[Versioned registry] --> D
    D --> F[(Persistent financial ledger)]
    F --> G[Tenant and workflow rollups]
    G --> H[Budget alerts and chargeback]
    I[Provider invoices] --> J[Reconciliation]
    F --> J
    A --> K[OpenTelemetry Collector]
    D --> K
    K --> L[Operational dashboards]
```

This deployment is conceptual. Commit a unique event ID and the financial record atomically before acknowledging Kafka offsets. An offset replay should leave the original amounts intact. Consumer lag and late usage make the rollups eventually consistent. Expose data freshness and replay unresolved records through an audited correction process.

Allocate costs to the tenant and cost center valid at execution time. Define a documented allocation rule for shared work before internal chargeback. Reconcile by provider, period, model and currency against invoice lines. Investigate contract discounts, rounding, tool charges, embeddings, storage, taxes and other fees separately.

Traces help diagnose expensive calls but can be sampled, delayed or dropped. Telemetry delivery lacks ledger uniqueness and correction guarantees. Keep request IDs, trace IDs and unbounded tenant IDs out of metric labels to bound series growth. Use controlled dimensions such as calculation status. Protect event-level data with restricted storage access.

## Budget monitoring workflow

```mermaid
flowchart TD
    A[Tenant records in reporting window] --> B[Select budget currency]
    B --> C[Calculated spend]
    B --> D[Estimated spend]
    B --> E[Flag unresolved or excluded records]
    C --> F[Evaluate calculated percentage]
    C --> G[Evaluate combined percentage]
    D --> G
    E --> H[Report coverage and alerts]
    F --> H
    G --> H
```

Compare unrounded amounts to limit times threshold. Never convert missing spend to zero. A currency outside the selected budget is excluded and flagged. Alerting tolerates delay. Strict enforcement would require a separate synchronous design.
