# Prompt lifecycle architecture

## Prompt lifecycle

```mermaid
flowchart LR
    A[Author JSON in Git] --> B[Validate template and generation contract]
    B --> C[Compute SHA-256]
    C --> D[Register immutable revision]
    D --> E[Stage explicit version]
    E --> F[Canary replay]
    F --> G[Promote]
    G --> H[Observe resolved version]
    H --> I[Rollback alias if needed]
```

The demo exercises deployment mechanics. A production workflow can require review, schema compatibility checks and evaluation gates before exposure. Quality scoring is outside this phase.

## Prompt registry and resolution

```mermaid
sequenceDiagram
    participant App
    participant Manager as Deployment manager
    participant Registry
    participant Renderer
    App->>Manager: Resolve name and environment
    Manager->>Registry: Fetch explicit name and version
    Registry-->>Manager: Frozen revision and digest
    Manager-->>App: Pinned revision
    App->>Renderer: Revision and input values
    Renderer->>Renderer: Validate exact names and types
    Renderer-->>App: Two messages in memory
```

Validate caller variables, model support and expected response schemas before shifting an alias. Pinning a revision protects in-flight calls when another deployment occurs.

## Environment promotion and rollback

```mermaid
flowchart TD
    A[Development] --> D[1.2]
    B[Staging] --> E[1.1]
    C[Production starts at 1.0] -->|Explicit promotion| F[Production 1.1]
    F -->|Rollback event| G[Production 1.0 restored]
```

Each move appends the old and new versions, environment, prompt name, UTC timestamp and reason. A rollback targets the previous version of the same name and environment. It cannot undo already returned responses. In production atomically update the alias and audit log, use a revision check to reject stale writers and include authenticated actor identity.

## Canary traffic routing

```mermaid
flowchart TD
    A[Session identifier] --> B[SHA-256 and first 32 bits]
    B --> C{Below threshold?}
    C -->|Yes| D[Candidate 1.1]
    C -->|No| E[Stable 1.0]
    D --> F[Render pinned revision]
    E --> F
    F --> G[Trace metadata only]
```

Resolve the stable revision, candidate and threshold from one configuration snapshot. A rollback should also remove candidate exposure. The replay ends before promotion so there is no persistent traffic policy to clear.

## Enterprise prompt management architecture

```mermaid
flowchart LR
    A[Git authors and reviewers] --> B[CI schema checks and evaluation gates]
    B --> C[Central artifact registry]
    C --> D[Deployment control plane]
    D --> E[Atomic aliases and audit history]
    E --> F[Runtime resolver]
    C --> G[Distributed artifact cache]
    G --> F
    F --> H[Application workers]
    H --> I[OpenTelemetry]
    I --> J[Usage, cost and latency analysis]
    H -.-> K[Optional LangSmith evaluation workflow]
```

This is a production design sketch. Choose one publishing authority when combining Git-based authoring and a centralized platform such as LangSmith. Map external revision IDs to internal digests. Review redaction, retention and tenant isolation before sharing data with any service.

Cache immutable artifacts by digest. Version mutable alias snapshots separately and use invalidation plus a bounded lifetime to limit stale routing. Verify the digest on fetch and define when a last-known-good revision is safe to use during outages. Monitor propagation lag across workers during rollback. Apply least privilege to read, publish and promote operations and preserve an append-only audit history.
