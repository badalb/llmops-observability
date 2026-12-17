# Architecture guide

The repository implements ten local entry points around shared telemetry and typed records. It has no running server. Later modules import earlier contracts by their numbered package paths using Python's import machinery.

## Runtime paths

```mermaid
flowchart TD
    C[Shared configuration and telemetry] --> T[Tracing demo]
    U[Usage events] --> L[Cost ledger]
    P[Prompt revisions] --> B[Benchmark runner]
    T -.-> B
    L --> B
    D[Duration summaries] --> B
    B --> E[Evaluation orchestrator]
    E --> S[Immutable local runs]
    S --> G[Quality gate CLI]
    P --> A[Agent workflow]
    L --> A
    A --> M[Production monitoring replay]
    E --> M
    G -.-> M
```

Solid arrows show data or component reuse. Dashed arrows show a shared pattern or analysis helper. The benchmark and agent exercises use an isolated tracer provider. Phase 10 reuses the regression change calculation without running a release gate.

## Contracts and boundaries

| Layer | Implemented contract | Important boundary |
| --- | --- | --- |
| Request trace | One trace, nested spans and sanitized events | Sampling can lose observations |
| Usage and cost | Stable usage event, execution attempt, source and versioned Decimal price | Redelivery is distinct from retry |
| Timing | UTC metadata and elapsed durations | Synthetic and measured durations use separate populations |
| Prompt | Frozen template, variable contract, model settings and content digest | An environment alias can move |
| Evaluation | Dataset digest, rule version, planned cases and scores | Preserve incomplete runs and compare like populations |
| Regression | Reviewed run digest, policy fingerprint and paired changes | Eligibility cannot approve a baseline |
| Agent | Root task, delegated runs and unique model and tool steps | Sum leaf usage once |
| Monitoring | Half-open time window, scoped snapshot, objectives and alert state | Health and notification state can diverge |

## Where to start

Use the [Phase 1 trace hierarchy](../concepts/01_llm_tracing/architecture.md) for local instrumentation, the [Phase 6 benchmark architecture](../concepts/06_model_benchmarking/architecture.md) for offline comparisons and the [Phase 10 diagrams](../concepts/10_production_monitoring/architecture.md) for service monitoring. The [enterprise blueprint](enterprise_monitoring_blueprint.md) describes additional infrastructure and controls needed to operate at scale.
