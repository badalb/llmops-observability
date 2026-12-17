# LLMOps engineering interview guide

Use the questions below for a design discussion. Follow each section link for the exercise's implementation questions and concise answers.

## 1. [LLM tracing](../concepts/01_llm_tracing/interview_questions.md)

- **How would you instrument a RAG request spanning several services?** Start one ingress trace, propagate context, time retrieval and generation separately and record a sanitized exception at its source. Use span links for asynchronous completions.
- **How would you investigate disappearing child operations?** Check context propagation, sampling decisions, exporter drops and trace retention. Compare trace counts with independent request counters.

## 2. [Token monitoring](../concepts/02_token_monitoring/interview_questions.md)

- **Which identity should an idempotent usage pipeline enforce?** Deduplicate immutable event IDs while retaining each distinct provider attempt. A retry may consume additional tokens.
- **How would you reconcile a stream with no usage trailer?** Preserve unknown usage, retain a safe provider correlation reference and apply a reviewed correction when authoritative usage arrives.

## 3. [Cost monitoring](../concepts/03_cost_monitoring/interview_questions.md)

- **How should a backfill handle a contract change?** Resolve the applicable immutable rate at execution time. Record currency and version alongside each calculation.
- **What would you investigate if cost per success doubles without traffic growth?** Check retry volume, model mix, cache hits, context size, pricing changes and a falling success denominator.

## 4. [Latency monitoring](../concepts/04_latency_monitoring/interview_questions.md)

- **How can token throughput stay healthy while first content slows?** Examine provider queues, retrieval, connection setup, prompt prefill and proxy buffering independently of decode speed.
- **How do you establish a fleet latency objective?** Define eligible requests, instrument a bucket at the deadline and combine compatible bucket counts. Track timed-out calls independently.

## 5. [Prompt lifecycle](../concepts/05_prompt_versioning/interview_questions.md)

- **What would you freeze for reproducibility?** Template content, variable contract, model settings, retrieval revision and the resolved artifact digest. Preserve runtime provenance under access controls.
- **How can concurrent promotions fail?** Two writers can both read an old alias. Use a conditional update and commit the audit entry atomically. Verify cache convergence and canary routing afterward.

## 6. [Model benchmarking](../concepts/06_model_benchmarking/interview_questions.md)

- **How would you compare a cheap unreliable model with a slower accurate one?** Run paired cases, count all attempts, compare cost per successful task and apply hard business constraints before choosing among eligible candidates.
- **What would invalidate an apparent benchmark win?** Leakage, different task populations, changed scoring rules, too few examples or provider variation. Use a holdout and repeated trials.

## 7. [Continuous evaluation](../concepts/07_continuous_evaluation/interview_questions.md)

- **How can conditional quality reach 100% while user outcomes worsen?** Missing or failed calls can remove hard cases from the scored population. Inspect attempted, evaluated and successful counts.
- **How would you keep scoring off the critical path?** Sample approved references, queue them for idempotent workers and record inclusion probability, evaluator version, lag and unresolved cases.

## 8. [Quality regression](../concepts/08_quality_regression/interview_questions.md)

- **Why can stable aggregate success still block a release?** An improvement in one task can mask a critical loss elsewhere. Pair outcomes by example ID and inspect protected categories.
- **Who should control the baseline?** A reviewer independent of the candidate author should approve a fixed reference and policy. Missing mandatory evidence should prevent eligibility.

## 9. [Agent observability](../concepts/09_agent_observability/interview_questions.md)

- **How would you diagnose a repeated tool call?** Compare operation, result and meaningful state fingerprints. Distinguish a recovered retry from repeated work without progress.
- **How would you enforce a budget across delegated workers?** Reserve shared capacity atomically, scope tool permissions, settle actual usage once per attempt and reconcile abandoned reservations.

## 10. [Production monitoring](../concepts/10_production_monitoring/interview_questions.md)

- **Why can the incident remain active after a healthy window?** The recovery period prevents rapid state oscillation. Missing telemetry cannot confirm restoration.
- **How would you detect one tenant's degradation without unbounded metrics?** Keep aggregate service metrics bounded and compute authorized tenant summaries from scoped events with minimum sample checks.

### Principal engineer system design

**Design an enterprise LLMOps and observability platform supporting multi-tenant RAG and agentic AI applications.**

1. **Requirements.** Define user-visible success, latency and spend limits, permission boundaries, regional constraints and evaluation freshness. Ask for expected concurrency, tenant skew and incident ownership.
2. **Architecture.** Put authenticated ingress before RAG and agent workers. Separate synchronous inference from durable usage, offline scoring and protected release-control services.
3. **Telemetry.** Propagate OpenTelemetry context, use bounded metrics and retain sanitized action metadata. Link asynchronous tasks to their producers. Monitor the observability pipeline itself.
4. **Evaluation.** Combine versioned golden tests with selected production examples. Preserve sampling probabilities, calibrate human and automated scores, and report missing evidence.
5. **Cost management.** Capture each attempt with a stable event identity. Price by effective contract, isolate currencies, reconcile invoices and include failed attempts in cost per success.
6. **SLOs.** Define eligible populations for completion, latency and sampled task success. Publish coverage and freshness beside quality. Track remaining error budgets and multiple burn windows.
7. **Alerting.** Deduplicate sustained incidents, route by service owner and require fresh recovery evidence. Give verified security violations a separate immediate path.
8. **Security.** Scope reads, caches and tool calls to authenticated tenants. Enforce least privilege, encrypted storage, redaction, retention and human review of sensitive actions.
9. **Scalability.** Partition event streams, bound exporter queues, scale evaluation workers from lag and aggregate compatible histograms. Plan for duplicate delivery, regional outages and backfills.
10. **Governance.** Separate authoring, approval and deployment permissions. Preserve baseline and policy digests, inspect paired regressions, stage canaries and document rollback authority.

Conclude by walking through an incident where a new retrieval index damages evidence quality for one tenant while fleet availability stays healthy. The [enterprise blueprint](enterprise_monitoring_blueprint.md) develops the design alternatives.
