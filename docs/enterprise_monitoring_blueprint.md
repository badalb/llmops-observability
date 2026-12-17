# Enterprise monitoring blueprint

## Scope

The repository runs local exercises with Python, OpenTelemetry, JSON and deterministic fixtures. The following design is a deployment proposal. None of the external services, retention periods or access policies described here is installed or enforced by the demo.

## Requirements and architecture decisions

A shared platform should support tenant-isolated RAG requests and long-lived agents, keep monitoring overhead bounded, explain quality changes and reconcile usage even when tracing is sampled. Separate request execution from evaluation, financial accounting and release control. Each has different durability, access and latency requirements.

```mermaid
flowchart LR
    U[Authenticated clients] --> G[Gateway and tenant policy]
    G --> A[RAG services and agent workers]
    P[Versioned artifacts and model settings] --> A
    A --> X[Providers, retrieval and tools]
    A --> O[Regional OpenTelemetry collectors]
    O --> M[Metrics, traces and logs]
    A --> B[Outbox and event stream]
    B --> L[Usage ledger and rate resolver]
    B --> E[Evaluation workers]
    E --> D[Protected evaluation history]
    D --> Q[Reviewed comparison service]
    M --> H[Health and burn monitoring]
    L --> H
    D --> H
    H --> I[Incident management and human review]
```

| Responsibility | Candidate choices | Decision criterion |
| --- | --- | --- |
| Instrumentation and transport | OpenTelemetry SDK and regional collectors, managed OTLP endpoint | Portability, network boundaries, redaction and backpressure |
| Metrics and alerts | Prometheus, managed time-series service, Alertmanager | Query load, retention, region and paging ownership |
| Traces and logs | Jaeger or Tempo, centralized log search, managed observability service | Sampling, cross-signal links, data residency and investigation latency |
| Dashboards | Grafana or existing enterprise BI | Operational panels versus access-controlled financial analysis |
| Event transport | Kafka, managed durable queues or streams | Replay horizon, ordering needs, lag visibility and operational burden |
| Accounting and analysis | Relational ledger plus warehouse, or transactional event store | Idempotency, corrections, retention, audit and query cost |
| Prompt and evaluation control | Git-reviewed artifacts or centralized registry such as LangSmith | Approval controls, revision history and permitted data sharing |

## How the ten concepts work together

1. **Tracing.** Create a root span at ingress. Propagate context across synchronous calls and use span links across queues. Keep trace access separate from financial records.
2. **Token monitoring.** Persist an event ID for redelivery and an attempt ID for each execution. Preserve provider, estimated and unknown usage separately.
3. **Cost monitoring.** Resolve rates by provider, model and execution time. Use Decimal arithmetic, isolate currencies and reconcile corrections to invoice lines.
4. **Latency monitoring.** Time first visible content, total completion and stage boundaries. Aggregate compatible histograms. Measure queue time separately.
5. **Prompt versioning.** Publish reviewed immutable artifacts. Pin a revision per request and record its digest and model settings. Protect alias updates with concurrency checks.
6. **Benchmarking.** Compare candidates on a representative, blinded holdout. Measure uncertainty, failure rates and spend per successful task.
7. **Continuous evaluation.** Stream approved references to workers. Record selection probabilities, evaluator versions, missing labels and freshness. Maintain separate offline and traffic series.
8. **Regression detection.** Require independent baseline approval. Record policy identity and signed evidence. Separate gate evaluation from rollout permissions.
9. **Agent observability.** Track workflow identity, per-tool authorization, retries and resource reservations. Reconcile unique child events and fence side effects on resume.
10. **Production monitoring.** Join window-level signals by bounded service, region, workload and revision groups. Keep tenant drill-down in authorized storage. Route incidents by ownership.

## Scale and reliability

Partition by service and a hashed request key to avoid hot tenants. Preserve ordering only where necessary. Use transactional outbox writes and unique consumer keys. Commit offsets after durable processing. Treat late usage as explicit corrections. Monitor queue depth, oldest pending age, dropped spans and collector saturation. Keep bounded queues and export off the user path.

For throughput planning, estimate events per second from requests per second times attempts per request times records per attempt. Multiply by serialized size, replication and retention. Load-test retry bursts and long agent traces. Use regional aggregation and downsampling for older operational data. Avoid merging percentile values. Deduplicate cross-region replay and retain event-time watermarks.

## Privacy, security and retention

Derive tenant identity at trusted ingress. Enforce tenant filters in storage, caches, exports and support tooling, with separate encryption keys or dedicated infrastructure for higher assurance tenants. Authenticate service calls, rotate secrets, audit privileged queries and control outbound provider destinations. Never rely on a caller-provided tracing header for authorization.

Define retention by data class. A starting proposal could keep redacted debug traces for seven days, operational aggregates for 90 days and selected evaluation artifacts for a reviewed release cycle. Determine financial and audit retention separately with legal and security owners. Apply deletion to derived stores and backups according to policy. Avoid collecting payloads by default. Subject exceptional human-review datasets to explicit approval and expiry.

Use a cardinality budget per instrument. Allow only bounded attributes such as environment, workload class, model family, operation and result. Keep full hashes, instance IDs and tenant keys out of metric labels. Use protected trace exemplars and scoped ledger queries for investigation.

## Evaluation economics and governance

Estimate daily evaluation spend from selected requests, average evaluation tokens, model rates and reviewer minutes. Include retries and backfills. Use deterministic checks first, then calibrated judge models or human review where ambiguity warrants the cost. Oversample rare critical categories with recorded inclusion probabilities. Inspect disagreement and dataset drift before changing thresholds. Separate release test costs from user inference costs.

## SLOs and incident response

Define eligible populations and exclusions with product owners. Set service and workload objectives, including quality freshness. Use short and long burn windows to distinguish spikes from sustained loss. Do not silently infer complete quality from sparse feedback. Route security events through a separate restricted escalation path.

When quality falls after a deployment, verify evaluation freshness and sampling, scope affected tenants, inspect retrieval and model traces, and replay matched examples with one configuration change at a time. Record competing hypotheses and assign an incident owner. A reviewer authorizes mitigation through the deployment system. Verify restoration on fresh traffic before resolving the incident. Preserve a redacted timeline, lessons learned and follow-up tests.
