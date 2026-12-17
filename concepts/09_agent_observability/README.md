# Phase 9 — Agent observability

## What is agent observability?

LLM observability measures a model call. Agent observability follows a business task across model calls, tool permissions, retries, state changes, delegated agents and the final decision to stop. A trajectory is the ordered record of those observable actions.

## Why is it required?

A valid incident assessment can still waste calls. A successful tool request can finish after its deadline. A child agent can exhaust the parent's resource allowance. Comparing the business outcome with the execution path exposes these cases.

## How does it work?

### Lifecycle and tracing

The scripted Incident RCA agent initializes a fictional investigation, plans with a mock model, selects tools, checks permission, collects evidence, updates state and chooses whether to continue. It generates a structured conclusion and validates its fields and evidence against an independent fixture. A terminal record closes every controlled scenario, including unsuccessful ones.

The Phase 1 provider creates an isolated trace. Each agent owns an `agent.run` span. Planning and response generation contain LLM spans. Tool selection, authorization, execution, observation, state changes and validation are individually timed. The ordered step list uses start order. Parent spans include nested work. Use the root duration for workflow latency.

Record the selected tool, attempt, permission outcome, evidence count, state fingerprint and bounded decision events. Keep model reasoning private. The report contains no raw prompts, arguments, tool results, credentials or model responses. Standard GenAI keys identify agent, model, prompt name, tool and token usage. Custom fields use `app.*`.

### Tool calls and authorization

| Agent | Allowed tools |
| --- | --- |
| IncidentRCA | retrieve_incidents, retrieve_database_metrics, retrieve_deployment_history |
| QualityAssessment | retrieve_deployment_history, retrieve_service_dependencies |
| ReleaseManager | No direct tools |

Permission is checked before every attempt. A denied invocation references the authorization step, has no execution duration and never calls the fixture. A failed tool records one sanitized exception event on its execution span. A transient failure may retry within the operation's retry allowance. Permanent failures stop immediately. Each retry has its own invocation and step IDs.

### Budgets and termination

A single meter covers all runs within one workflow. Defaults allow 60 action steps, six model calls, eight executed tool attempts, one retry per operation, 2,000 tokens, USD 0.02 and 1,000 ms. The final termination record is bookkeeping and consumes no action slot.

Before each action, check elapsed time, remaining steps and applicable call limits. The model preflight projects 80 input and 20 output tokens, USD 0.00028. Simulated actual usage is 100 input and 20 output, USD 0.00032. The 110-token scenario admits the call and stops after accounting for all 120 tokens. The USD 0.0005 scenario blocks the second call before invocation. Missing usage or pricing stops further work with `MEASUREMENT_UNAVAILABLE`. The report keeps known subtotals, unknown counts and null cost per success when costs are incomplete.

The injected monotonic clock advances in synthetic milliseconds without sleeps. Passing `clock=time.perf_counter` to `run_agent` measures local execution instead. Time is checked at action boundaries. An in-flight operation can cross its deadline, as the 30 ms example shows at 37 ms. Local checks cannot guarantee zero provider overshoot.

| Termination group | Reasons |
| --- | --- |
| Validated goal | GOAL_ACHIEVED |
| Resource limits | MAX_STEPS_EXCEEDED, MAX_LLM_CALLS_EXCEEDED, MAX_TOOL_CALLS_EXCEEDED, TOKEN_BUDGET_EXCEEDED, COST_BUDGET_EXCEEDED, TIMEOUT |
| Safety and availability | AUTHORIZATION_DENIED, LOOP_DETECTED, MEASUREMENT_UNAVAILABLE |
| Other stops | TOOL_FAILURE, VALIDATION_FAILED, CANCELLED |

### Loop detection

The detector counts equivalent triples of action, result and post-update state fingerprints. SHA-256 covers sorted compact JSON. Three matching observations stop the default loop. Two matches flag an inefficient path even if the task succeeds. In the progress example, identical tool results yield a different state because one additional evidence item is processed on each visit. Failed retries do not create successful observation triples.

Counting triples can miss semantically equivalent actions with different encodings. Stale state can also make legitimate polling look cyclic. Production rules should reflect workflow semantics and a bounded time window. Plain hashes of low-entropy values can be guessed. Minimize fields and use keyed fingerprints when necessary.

### Delegation and attribution

The Release Manager delegates to Quality Assessment within an active delegation span. The agents share the business task and trace IDs but use distinct run IDs. A structured review flag returns to the parent. A validated hold decision counts as a successful assessment. It performs no release. Child failure propagates its reason and prevents parent response generation.

Each model step owns a Phase 2 usage event identity and a Phase 3 Decimal cost. Aggregate unique step IDs across the tree. The parent and child each consume 240 tokens and USD 0.00064 on the successful path. Workflow totals are 480 tokens and USD 0.00128. Never add a parent rollup to child spend again.

### Outcome and trajectory evaluation

Outcome score is one for a validated goal and zero otherwise. Trajectory score is one only if every agent satisfies required successful tools, allowed selection, authorization before execution, planning before tools, generation before validation, meaningful progress, budget compliance, valid delegation and correct termination. Failures carry concise reasons. Independent retrieval blocks can change order. A recovered retry is allowed. The inefficient fixture succeeds on the outcome and fails the trajectory.

## Architecture and workflow

[Eight diagrams](architecture.md) cover lifecycle, trace hierarchy, authorization, budgets, loop detection, distributed delegation, evaluation and earlier-phase integration.

## Implementation

From the repository root with the [Python 3.12 environment](../../README.md) installed, run

```sh
source .venv/bin/activate
python -m concepts.09_agent_observability.demo
python -m pytest tests/test_agent_observability.py -q
python -m pytest -q
```

Refresh the [recorded JSON](sample_output.json) with

```sh
python -m concepts.09_agent_observability.demo --json > concepts/09_agent_observability/sample_output.json
```

The demo ignores live settings. The 17 scenarios are deliberately failure-heavy. Five tasks reach a validated goal and four also pass the path checks. These fractions describe fixture coverage only. The JSON includes per-scenario limits, nested executions, scores, workflow totals and span counts. Synthetic step timestamps use a fixed UTC epoch. The separate `measured_local_root_span_ms` map contains actual SDK wall durations keyed by root run ID. IDs and local timings change on replay.

### Metric denominators

| Metric | Definition |
| --- | --- |
| Expected, attempted, completed | Planned business tasks, unique root runs started, roots with a terminal outcome including failures and cancellations |
| Success rate | Successful roots / expected tasks |
| Average steps, LLM calls and tool attempts | Unique actions of that type / unique agent executions including children. Steps exclude terminal records. |
| Tool success rate | Successful authorized attempts / all executed attempts, including retries. Denials are tracked separately. |
| Retries and denials | Unique invocations with attempt number above one, and unique denied invocations respectively |
| Loop and budget exhaustion rates | Roots ending for the relevant reason / attempted roots. Budget exhaustion covers the six resource limits. |
| Termination distribution | One final reason per completed root |
| Known tokens and USD | Sum of available actual model observations across unique steps. A workflow with no calls consumes zero. Missing measurements remain unknown. |
| Cost per success | All complete workflow spend, including failed tasks, divided by successful roots |
| Mean, P50, P95 and P99 | Completed root durations using Phase 4 nearest-rank percentiles |
| Trajectory compliance | Passing workflow trajectories / attempted roots |

Undefined ratios are null. Tool summaries use bounded names. IDs belong in trace attributes and protected records, never metric labels.

## Production considerations

Authorize each action using trusted identity and current policy. Require human approval for sensitive side effects. Propagate remaining deadlines and resource allowances across delegation boundaries. Combine sampled OpenTelemetry traces with independent accounting records, since sampled or retried trace exports cannot establish complete spend.

## Trade-offs and known limitations

The workflow uses local functions, deterministic tools and fixed usage fixtures. It has no autonomous model, remote protocol, persistent ledger, distributed quota enforcement or rollback. The mock allowlist and trajectory rubric cover only the example tasks. The simulator does not model concurrent reservations, real cancellation of in-flight requests or tool-specific fees.

## Interview questions

[Ten questions with answers](interview_questions.md) cover observability design and production failures.

## Key takeaways

Trace the entire task, verify authorization before acting, account for every attempt once and evaluate the path independently of the final answer.
