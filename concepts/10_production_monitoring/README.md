# Phase 10 — Production monitoring

## What is GenAI production monitoring?

Production monitoring asks whether an application is available, useful, affordable and operating within its permissions. Traditional monitoring can show a healthy endpoint while every evidence citation is wrong. This offline exercise puts operational and evaluation signals in the same UTC window so an investigator can test both explanations.

## Six pillars

| Pillar | Question | Example evidence |
| --- | --- | --- |
| Operational reliability | Do requests reach a terminal response? | Throughput, failures, timeouts, retries |
| Performance | How long do users wait? | P50, P95, P99, token-level TTFT |
| AI quality | Are answers supported and useful? | Task success, schema, evidence and abstention checks |
| Financial efficiency | Is the workload affordable? | Tokens, known USD, utilization and cost per success |
| Agent behavior | Are agents making progress? | Tool failures, loops, budget stops and termination reasons |
| Security | Were policy boundaries challenged? | Fictional denial, policy and injection signals |

Monitoring completeness cuts across all six. A quiet dashboard can reflect missing or stale data.

## Implementation and execution

Use the [repository setup](../../README.md) with Python 3.12. From the project root, run

```sh
source .venv/bin/activate
python -m concepts.10_production_monitoring.demo
python -m concepts.10_production_monitoring.demo --json > concepts/10_production_monitoring/sample_output.json
python -m pytest tests/test_production_monitoring.py -q
```

The demo replays 24 consecutive one-minute windows. It never invokes a live model, deploys a change or sends a notification. The [recorded dashboard](sample_output.json) includes synthetic traffic, simulated security signals, illustrative USD pricing, current health, SLO observations, alert states, tenant views and investigation hypotheses. The local SDK measures real Python execution, while dashboard request and agent times come from deterministic fixtures.

## Monitoring architecture

See [nine diagrams](architecture.md) and the [enterprise blueprint](../../docs/enterprise_monitoring_blueprint.md). The aggregator filters by application, environment, measurement source and half-open UTC interval [start, end). Optional model, workload and tenant filters operate on original events. Supply the expected population for that scope. A request ID doubles as the usage event ID in this one-call fixture. Exact replays collapse and conflicting duplicates fail. A multi-call integration should retain a separate ID per model attempt.

Metrics quantify populations. Traces show dependencies and configuration. Structured logs record operational events. Evaluation records retain the rubric, case population and scores. The replay correlates configuration metadata without attaching prompts, responses or credentials to telemetry.

## Metric definitions

| Metric | Population and calculation |
| --- | --- |
| Expected, attempted | Planned requests from a separate count and unique observed request events |
| Completed, successful | Completed includes success and terminal error responses. Successful counts only success. Timeouts and incomplete requests lack a response. |
| Completion, failure | Completed / expected with confirmed telemetry. Failed responses plus timeouts / attempted. These rates need not sum to one. |
| Throughput, retry, timeout | Attempted / window seconds, requests retried at least once / attempted, timeouts / attempted |
| Latency | Nearest rank over raw observed request durations, including timeout durations. A missing duration invalidates the P95 SLO for the window. Never average node percentiles. |
| TTFT | Maximum time to first token over token-timed streaming requests. No streaming traffic means not applicable. Missing required timing means unknown. |
| Sampling and coverage | Selected / attempted and evaluated / attempted. The healthy fixture selects every second event. |
| Task success, quality pass | Passes / selected and passes / evaluated. A missing selected evaluation makes the task SLO and quality error budget unknown. |
| Evidence, schema, abstention | Passing deterministic task checks / evaluated cases of that type, with counts. Structured checks include expected values and types. |
| Freshness | Window end minus the newest evaluation result timestamp in seconds. The stale fixture represents a cached evaluation batch aged 600 seconds. |
| Token and cost totals | Known input and output counts and sum of priced usage. Unknown usage and missing prices have separate counts. Money uses Decimal and JSON strings. |
| Mean cost, utilization | Complete USD spend / attempts and complete USD spend / configured window allowance. Tenant summaries use the same illustrative allowance per view. |
| Cost per successful task | Spend for the sampled cohort, including its failures, divided by sampled passes. Suppressed for incomplete cohort cost, missing scores or zero passes. |
| Agents | Independent Phase 9 probe cohort per window. Task success, loops and budget stops are per root. Steps average over unique parent and child executions. Tool success uses executed attempts including retries. The probe ledger stays separate from application spend. |
| Security | Count requests carrying each explicit synthetic flag. The sum counts flags, so one request can trigger three signals. No detector is implemented. |

The independent Phase 7 offline reference scores 17 of 18 planned cases, giving 94.44% coverage. Online replay coverage is 50 of 100 in a healthy window. These denominators answer different questions. Missing measurements are null. Observed counts, including zero observed events, remain visible.

## SLI, SLO and SLA

A service level indicator (SLI) is an observation with a sample count. A service level objective (SLO) sets its target and direction. A service level agreement (SLA) is a separate commitment with contractual scope and consequences. This demo does not implement an SLA.

The [policy](monitoring_policy.json) contains illustrative thresholds for this workload. Derive actual targets from user expectations, risk, measured distributions and contractual obligations. Each SLO row contains direction, target, minimum samples and health dimension. Equality meets the target. Missing or undersampled required measurements are UNKNOWN. Absent optional workloads are NOT_APPLICABLE.

| Objective | Target |
| --- | ---: |
| Completion / failure | ≥98% / ≤2% |
| P95 / maximum TTFT | ≤350 ms / ≤120 ms |
| Sampled task success | ≥90% |
| Evidence / schema / abstention | ≥75% / ≥80% / ≥80% |
| Agent success | ≥75% |
| Mean request cost | ≤USD 0.001 |
| Evaluation coverage / age | ≥40% / ≤180 seconds |

### Error budgets and burn

For eligible count N, successful count G and success target T, permitted failures are floor(N × (1 − T)). Consumed failures are N − G. Remaining failures can be negative. Consumption percentage uses the integer allowance. Burn rate divides observed failure fraction by the unrounded allowed fraction. Burn of 1× spends at the target rate.

A 98% completion objective permits two misses per 100. One miss consumes 50% and burns at 0.5×. Ten consume 500%, leaving −8 and burning at 5×. Reaching the allowance exactly exhausts it while the target can still be met. With no discrete allowance, consumption percentage is null. At a 100% target burn is undefined. Any failure then exceeds the budget. Empty windows, insufficient samples and missing evidence return UNKNOWN.

Only completion and sampled task success receive event budgets. Sample selection bias, delayed labels and small populations limit generalization of the quality budget. A latency budget would count eligible requests completing within a defined deadline. A percentile or arithmetic mean alone does not provide the required event counts. The replay resets budgets per window. Production systems commonly use longer rolling periods and multiple burn windows.

## Alert lifecycle and application health

Alert policy rows specify name, metric, condition, threshold, severity, violation seconds, recovery seconds, minimum samples and cooldown seconds. Breach and exhaustion rules use SLO or budget status. Above and below rules use strict numeric thresholds. The SHA-256 identity includes application, environment, source and rule name.

A new violation enters PENDING. Persistence for the configured duration moves it to FIRING. A clean observation enters RECOVERING, followed by RESOLVED after sustained recovery. A brief violation returns to NORMAL. An unavailable metric breaks pending confirmation and cannot clear a firing alert. Missing data during recovery restores FIRING. The engine expects ordered, regularly delivered windows, including explicit empty windows. A duplicate window does not generate a new notification. A cooldown limits repeat emissions after reactivation. Critical security signals fire immediately. The report only records whether it would notify.

Current health is independent of alert confirmation timers. Confirmed availability or security violations take precedence as CRITICAL. Required unknown evidence takes precedence over ordinary degradation. Other confirmed breaches, including stale evaluations or excessive spend, yield DEGRADED. Otherwise applicable dimensions are HEALTHY. Health can recover before alert resolution.

## Reading the dashboard and investigating incidents

- **Prompt incident.** Completion stays at 100% and P95 at 244 ms while evidence validity falls to 0/13 and task success to 37/50. The prompt and retrieval changes both match the affected workload and five-minute lookback. Replay the same cases with one change at a time. Timing alone cannot establish causation. The restoration is a fictional approved change, with no deployment operation.
- **Tenant skew.** Global task success is 92%. Beta reaches only 60% and USD 0.00172 per request. Inspect scoped records with access controls. Tenant identifiers are excluded from metric labels.
- **Cost and latency.** Mean cost reaches USD 0.00344, tokens rise to 82,000 per window and P95 reaches 594 ms. Compare model rates, input sizes and application versions.
- **Agent degradation.** One probe loops, one encounters a permanent tool failure and one exhausts its step allowance. Inspect root termination reasons before attributing the issue to model quality.
- **Provider incident.** Simulated timeouts consume the completion budget. The following telemetry gap keeps active alerts firing until healthy observations resume.
- **Stale, sparse and security windows.** Stale scores breach the age target. Three samples cannot establish the task target. A critical simulated policy signal overrides otherwise healthy dimensions.

## Production considerations and limitations

Export bounded counters and histograms through an OpenTelemetry Collector. Prometheus and Grafana can serve metrics and dashboards, Jaeger or Tempo can hold traces, and a protected logging system can retain sanitized events. Alertmanager or an enterprise incident platform could group and route alerts by service and severity. These systems are design options only.

The replay has local in-memory state, no persistent incident deduplication, no distributed watermark processing and no notification delivery. A real pipeline needs late-event handling, protected tenant drill-down, independently monitored telemetry, secure retention and accountable human review. The synthetic workload cannot predict service performance.

## Interview questions

[View 15 questions and answers](interview_questions.md).

## Key takeaways

Monitor task outcomes alongside transport health. Retain denominators, scope and evidence freshness. Treat a temporal match as an investigation lead. Confirm recovery with fresh observations.
