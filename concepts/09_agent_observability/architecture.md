# Agent observability architecture

## Agent execution lifecycle

```mermaid
flowchart LR
    A[Initialize] --> B[Plan]
    B --> C[Select tool]
    C --> D[Authorize and execute]
    D --> E[Observe result]
    E --> F[Update state]
    F -->|More evidence| C
    F -->|Ready| G[Generate assessment]
    G --> H[Validate]
    H --> I[Record outcome and terminate]
    D -->|Denied or exhausted| I
    F -->|Loop| I
```

A controlled stop prevents further actions. One terminal record captures the business outcome independently of how many intermediate operations succeeded.

## Agent tracing hierarchy

```mermaid
flowchart TD
    R[agent.run] --> A[initialization]
    R --> B[planning]
    B --> C[llm_invocation]
    R --> D[tool_selection]
    R --> E[tool_authorization]
    R --> F[tool_execution per attempt]
    R --> G[observation]
    R --> H[state_update]
    R --> I[response_generation]
    I --> J[llm_invocation]
    R --> K[response_validation]
    R -.-> L[Termination event]
```

OpenTelemetry span context supplies parentage. Retries have separate spans. The tool that encounters an exception owns the sanitized event. Parent spans carry outcome status without duplicating the exception.

## Tool execution and authorization

```mermaid
flowchart TD
    A[Selected operation] --> B{Allowed for this agent?}
    B -->|No| C[Record denial and stop]
    B -->|Yes| D{Attempt capacity?}
    D -->|No| E[Terminate at limit]
    D -->|Yes| F[Execute fixture]
    F -->|Success| G[Result count and fingerprint]
    F -->|Failure| H{Transient and retries left?}
    H -->|Yes| B
    H -->|No| I[Propagate tool failure]
```

A production gateway should validate scopes, arguments and tenant boundaries at the tool itself. For sensitive actions, bind human approval to the exact operation and expiry. Require idempotency keys before retrying side effects.

## Execution budget enforcement

```mermaid
flowchart TD
    A[Proposed action] --> B[Check workflow clock and counts]
    B --> C{Within limits?}
    C -->|No| Z[Stop]
    C -->|Yes| D{Projected spend available and affordable?}
    D -->|No| Z
    D -->|Yes or non-model step| E[Execute and retain observation]
    E --> F[Check actual spend and elapsed time]
    F -->|Exceeded or unknown| Z
    F -->|Within limits| A
```

Local sequential execution shares one meter. Distributed execution needs atomic reservations, idempotent usage events, reconciliation of actual spend and recovery of abandoned reservations. Never reset a parent budget at a delegation boundary.

## Loop detection workflow

```mermaid
flowchart TD
    A[Canonical action digest] --> D[Count matching triples]
    B[Sanitized result digest] --> D
    C[Relevant state digest] --> D
    D --> E{Threshold reached?}
    E -->|Yes| F[LOOP_DETECTED]
    E -->|No| G[Continue and flag redundant work]
```

Only business progress belongs in the state fingerprint. Including timestamps or attempt IDs would make every action look new. For polling, incorporate a meaningful version or cursor and a bounded wait policy.

## Multi-agent distributed tracing

```mermaid
sequenceDiagram
    participant R as Release Manager
    participant D as Delegation span
    participant Q as Quality Assessment
    participant T as Local tools
    R->>D: Share task and remaining budget
    D->>Q: Child run in active trace
    Q->>T: Authorized history and dependency checks
    T-->>Q: Evidence or sanitized failure
    alt Valid assessment
        Q-->>D: Review flag
        D-->>R: Continue with structured decision
    else Child failed
        Q-->>D: Termination code
        D-->>R: Propagate and stop
    end
```

The demo uses local calls. For synchronous HTTP, inject W3C trace context into outgoing headers and extract it before opening the remote span. With A2A or MCP, propagate context through supported transport headers or agreed metadata. Verify context at trust boundaries and never treat trace identifiers as authorization. Carry durable task and parent run identity separately. For queued or long-running tasks, start a new worker trace with a span link to the initiating context. Link later joins to the producing spans and deduplicate usage by attempt identity.

## Agent trajectory evaluation

```mermaid
flowchart TD
    A[Workflow tree] --> B[Final goal and validation]
    A --> C[Tool prerequisites and ordering]
    A --> D[Authorization and resource limits]
    A --> E[State progress and delegation]
    B --> F[Outcome score]
    C --> G[Trajectory score and reasons]
    D --> G
    E --> G
    B --> G
```

Keep a separate failure reason for authorization, repeated work and invalid output. A correct answer can still conceal an inefficient investigation.

## Integration with previous LLMOps phases

```mermaid
flowchart LR
    A[Phase 5 prompt contract] --> B[Scripted workflow]
    B --> C[Phase 1 spans and events]
    B --> D[Phase 2 usage]
    D --> E[Phase 3 costs]
    B --> F[Phase 4 latency]
    B --> G[Phase 6 response checks]
    E --> H[Workflow metrics]
    F --> H
    G --> H
    H -.-> I[Potential Phase 7 historical evaluation]
    I -.-> J[Potential Phase 8 regression comparisons]
```

The dashed connections are future integration points. A production LangGraph workflow could instrument node transitions and checkpoint resumes. LangSmith could support redacted trajectory review alongside OpenTelemetry. Decide which system owns each span to avoid duplicate instrumentation. Keep raw prompts, hidden reasoning, tool payloads and secrets out of exports. Apply retention and access policies before sharing any records. Preserve errors and unusual trajectories in trace sampling while measuring fleet rates from independent complete counters.
