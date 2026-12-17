# Quality regression architecture

## Baseline and candidate comparison

```mermaid
flowchart LR
    A[Approval history] --> B[Verify baseline digest]
    C[Candidate run ID] --> D[Read candidate]
    B --> E[Check method and planned IDs]
    D --> E
    E -->|Compatible| F[Paired analysis]
    E -->|Incompatible| G[Inconclusive with reasons]
```

A pinned historical approval allows repeatable CI checks after the current reference changes. Compare the same holdout and rubric. Keep a separate series for changed labels or populations.

## Regression analysis

```mermaid
flowchart TD
    A[Comparable runs] --> B[Aggregate quality and operations]
    A --> C[Critical category rates and sample counts]
    A --> D[Pair examples by ID]
    B --> E[Structured comparison]
    C --> E
    D --> E
    E --> F[Policy checks and report]
```

A model can gain one easy case and lose a critical business case. Retain both transitions. For larger studies consider a paired binary test such as McNemar's test on discordant pairs and paired bootstrap intervals for performance changes. Repeat model executions and account for dependence among observations from the same case. Do not treat repeated calls as independent new holdout examples.

## Quality gate decision

```mermaid
flowchart TD
    A{Compatible?} -->|No| I[INCONCLUSIVE]
    A -->|Yes| B{Complete records?}
    B -->|No| C[Apply partial run policy]
    C -->|Default| I
    C -->|Block| F[FAIL]
    B -->|Yes| S{Enough evaluated cases?}
    S -->|No| I
    S -->|Yes| D[Evaluate all configured checks]
    D --> E{Blocking violation?}
    E -->|Yes| F
    E -->|No| G{Mandatory evidence missing?}
    G -->|Yes| I
    G -->|No| H[PASS with any warnings]
```

Missing metrics can be explicitly blocking. A warning carries evidence for review without independently preventing eligibility.

## CI/CD integration

```mermaid
flowchart LR
    A[Trusted evaluation artifacts] --> B[Offline gate CLI]
    P[Reviewed policy] --> B
    B --> C[Archive report and exit code]
    C -->|0| D[Eligible for separate review]
    C -->|1 or 2| E[Stop and investigate]
    D -.-> F[Optional controlled canary]
    F -.-> G[Monitor operational outcomes]
    G -.-> H[Human rollback decision]
```

Dashed stages are production options outside this exercise. A canary should track real tail latency, cost, safety and quality. Keep a known rollback target and a separately authorized response procedure.

## Baseline approval lifecycle

```mermaid
sequenceDiagram
    participant Reviewer
    participant Manager
    participant Store
    participant Gate
    Reviewer->>Manager: Approve completed run and state reason
    Manager->>Store: Verify reference and append digest record
    Gate->>Manager: Retrieve pinned or current approval
    Manager-->>Gate: Verified evaluation
    Gate-->>Reviewer: Decision and evidence
    Reviewer->>Manager: Separately approve replacement if justified
```

Production audit history should retain actor identity, reviewed run and policy digests, decision evidence and previous reference. Use protected immutable storage and concurrency checks. Passing the gate does not move the baseline.

## Integration with previous phases

```mermaid
flowchart TD
    A[Phase 5 prompt revision] --> B[Phase 6 runner and evaluator]
    C[Phase 2 token events] --> D[Phase 3 pricing]
    D --> B
    E[Phase 4 latency] --> B
    B --> F[Phase 7 run store]
    F --> G[Phase 8 comparison and gate]
    G --> H[Audit report]
    G --> I[Phase 1 OpenTelemetry]
```

Phase 7 supplies outcome and coverage history. Gate spans add decision, policy, references, eligibility and counts of warnings, blockers and paired regressions. Use run IDs for trace correlation. Keep unbounded identifiers out of metric dimensions and exclude raw model content from logs and reports.
