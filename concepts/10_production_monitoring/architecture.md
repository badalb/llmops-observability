# Production monitoring architecture

## Enterprise GenAI production monitoring

```mermaid
flowchart LR
    G[Authenticated gateway] --> A[RAG and agent applications]
    A --> M[Model and tool providers]
    A --> O[OpenTelemetry Collector]
    A --> E[Durable usage and evaluation events]
    O --> P[Prometheus]
    O --> T[Tempo or Jaeger]
    O --> L[Centralized logs]
    E --> W[Scoring and accounting workers]
    W --> S[Scoped analytical store]
    P --> D[Grafana]
    S --> D
    P --> R[Alertmanager and incident response]
```

This is the enterprise target. The runnable demo uses synthetic events, in-memory OpenTelemetry readers and local JSON output.

## Unified telemetry flow

```mermaid
flowchart LR
    A[Request records] --> D[Validate scope and deduplicate IDs]
    D --> B[UTC window]
    B --> C[Raw duration distribution]
    B --> E[Usage and cost records]
    B --> F[Sampled outcome records]
    G[Agent probe trees] --> H[Unique execution accounting]
    C --> I[Snapshot]
    E --> I
    F --> I
    H --> I
```

Preserve independent request and model attempt identities in multi-call systems. Derive fleet percentiles from raw durations or compatible merged histogram counts.

## Asynchronous quality evaluation

```mermaid
sequenceDiagram
    participant App
    participant Queue
    participant Worker
    participant Store
    App->>Queue: Selected request reference and inclusion probability
    App-->>App: Finish user response
    Queue->>Worker: Deliver approved reference
    Worker->>Store: Idempotent score and evaluator revision
    Worker->>Queue: Acknowledge after persistence
    Store-->>App: Coverage and latest evaluation time
```

The replay represents already joined evaluation observations. A deployed worker would handle late labels, expiry and retries without exposing user content on the event bus.

## SLO evaluation

```mermaid
flowchart TD
    A[Indicator and sample count] --> B{Applicable?}
    B -->|No| N[NOT_APPLICABLE]
    B -->|Yes| C{Available and enough samples?}
    C -->|No| U[UNKNOWN]
    C -->|Yes| D{Meets configured direction?}
    D -->|Yes| M[MET]
    D -->|No| F[BREACHED]
```

Choose minimum sample sizes per measurement. A missing token timestamp on an eligible stream differs from a workload without streaming.

## Error budget monitoring

```mermaid
flowchart LR
    A[Eligible event count] --> P[Floor permitted failures]
    B[Success target] --> P
    A --> F[Count unsuccessful events]
    G[Good event count] --> F
    P --> R[Remaining allowance]
    F --> R
    F --> O[Observed failure fraction]
    O --> X[Burn against allowed failure fraction]
    B --> X
```

A sampled quality budget describes only its evaluated population. Keep sampling weights and uncertainty visible in production.

## Alert lifecycle

```mermaid
stateDiagram-v2
    NORMAL --> PENDING: breach
    PENDING --> NORMAL: clears or evidence lost
    PENDING --> FIRING: duration satisfied
    NORMAL --> FIRING: immediate critical rule
    FIRING --> FIRING: continued or missing evidence
    FIRING --> RECOVERING: first clean observation
    RECOVERING --> FIRING: breach or evidence lost
    RECOVERING --> RESOLVED: recovery confirmed
    RESOLVED --> NORMAL: clean
    RESOLVED --> PENDING: new violation
```

Deduplicate by stable service and rule identity. Suppression affects delivery, never the underlying health classification.

## Multi-tenant monitoring

```mermaid
flowchart TD
    A[Trusted tenant identity] --> B[Protected request records]
    B --> C[Global bounded metrics]
    B --> D[Access-controlled tenant query]
    C --> E[Global SLO]
    D --> F[Alpha summary]
    D --> G[Beta summary]
```

Authorize every query against tenant scope. Prevent cache and export paths from bypassing access controls. Keep tenant names out of operational metric dimensions.

## Incident investigation

```mermaid
flowchart TD
    A[Confirmed anomaly] --> B[Identify workload and time window]
    B --> C[Match deployment and provider events]
    C --> D[Build competing hypotheses]
    D --> E[Inspect traces and replay paired cases]
    E --> F[Human review and mitigation]
    F --> G[Verify new evidence and recovery]
```

The demo stops at hypotheses. Recorded restoration events are historical fixtures. The system neither infers proof nor performs a rollback.

## Integration of all ten phases

```mermaid
flowchart LR
    T[1 Tracing] --> L[4 Latency]
    U[2 Tokens] --> C[3 Cost]
    P[5 Prompt identity] --> B[6 Benchmarking]
    B --> E[7 Continuous evaluation]
    E --> R[8 Regression analysis]
    T --> A[9 Agent observability]
    L --> M[10 Production monitoring]
    C --> M
    P --> M
    E --> M
    R --> M
    A --> M
```

Phase 10 reuses the trace provider, token records, cost ledger, latency summaries, prompt registry, deterministic evaluators, offline history, metric changes and workflow rollups. It does not invoke a release gate or change runtime configuration.
