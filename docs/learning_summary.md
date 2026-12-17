# Learning summary

## Phase 1 — LLM tracing

The [RAG exercise](../concepts/01_llm_tracing/README.md) connects four stages through a shared trace ID and explicit parent links. Generation took the longest in the recorded success run. These timings reflect simulated work.

The failure trace has four spans. Retrieval and context building finish normally. Generation owns the only exception event and both generation and the root report errors. Validation is absent because generation raised before it could start.

The same instrumentation supports console inspection and isolated in-memory tests. Verify topology, attributes and event ownership independently of wall-clock speed.

## Phase 2 — Token monitoring

The [token exercise](../concepts/02_token_monitoring/README.md) counts six executions from seven deliveries. Five known calls total 630 tokens, including 120 estimated tokens. One interrupted call has unknown usage. Use attempt identity for retries, event identity for replay and the count of known calls for the average. Keep detailed tenant aggregation separate from low-cardinality metrics.

## Phase 3 — Cost monitoring

The [cost exercise](../concepts/03_cost_monitoring/README.md) prices immutable Phase 2 events using execution-time rates. Five priced attempts contribute USD 0.01060 calculated and USD 0.00260 estimated. Two unresolved attempts leave alpha's budget incomplete. Separate monetary amounts by currency and track the quality of the underlying usage evidence.

## Phase 4 — Latency monitoring

The [latency exercise](../concepts/04_latency_monitoring/README.md) separates a measured local mock trace from synthetic timelines. Overlap saves 15 ms and a timeout plus backoff adds 50 ms. The synthetic workload has a 105 ms median and 285 ms P99. Preserve missing stream measurements and merge histogram counts across instances before estimating percentiles.

## Phase 5 — Prompt versioning

The [lifecycle exercise](../concepts/05_prompt_versioning/README.md) registers three immutable RCA revisions. A deterministic 10% canary selects 93 of 1,000 fictional sessions. Production moves from 1.0 to 1.1 and back to 1.0. The resolved digest links execution metadata to a specific template and generation contract without retaining evidence. Routing counts provide no quality assessment.

## Phase 6 — Model benchmarking

The [offline benchmark](../concepts/06_model_benchmarking/README.md) compares three fictional fixtures on 18 shared cases. Medium passes 16 tasks, completes 17 executions and meets all four example constraints. Every fixture is Pareto-optimal. A stricter latency requirement returns no selection. Keep missing answers in the denominator and distinguish illustrative rates from actual provider costs.

## Phase 7 — Continuous evaluation

The [continuous evaluation replay](../concepts/07_continuous_evaluation/README.md) stores eight run snapshots. Deployment and outage fixtures both pass 15 of 18 tasks. Schema failures explain the deployment result, while two failed executions and one missing response explain the outage. Compare compatible completed runs and retain partial observations with their original denominators.

## Phase 8 — Quality regression detection

The [offline regression gate](../concepts/08_quality_regression/README.md) compares candidates with an explicitly approved Phase 7 run. Fixing t15 and breaking t04 leaves success at 16/18 while structured output falls to 2/3. A critical threshold blocks the candidate. Missing evidence and incompatible methods prevent eligibility. Approval of a replacement reference is a separate operation.

## Phase 9 — Agent observability

The [agent replay](../concepts/09_agent_observability/README.md) distinguishes 17 root tasks from 19 agent executions. Five tasks achieve their goals and four also follow compliant trajectories. A shared meter accounts for delegated work once. Separate authorization outcomes, execution attempts, progress fingerprints and terminal reasons explain why a workflow stopped.

## Phase 10 — Production monitoring

The [production replay](../concepts/10_production_monitoring/README.md) combines 24 synthetic windows with SLOs, event budgets, scoped tenant summaries, monitoring freshness, incident hypotheses and stateful alerting. Completion stays at 100% while task success falls to 74% in the evidence incident. A later service-wide success rate of 92% hides a 60% tenant result. The timeout incident burns the allowed completion failure rate at 5×.

## Connecting the exercises

Start with the experience of a single user and locate the critical operation. Attribute token usage and spend to attempts. Record which artifact executed. Check representative answers and compare equivalent populations. Inspect tool permissions and delegated work. Then review service objectives, coverage and incident evidence together. The [blueprint](enterprise_monitoring_blueprint.md) explains what must change when moving from local exercises to a shared service.
