# Production considerations

Use this checklist when adapting the exercises. The local Python modules leave deployment, access control and operational ownership to the integrating system.

## Before collecting data

- Define service boundaries, authenticated tenant identity, invocation IDs and business outcomes. Map each field to its purpose, owner, retention period and permitted readers.
- Allowlist attributes before export. Suppress raw prompts, hidden reasoning, tool arguments, credentials and unsanitized provider exceptions. Treat even hashes as potentially identifying.
- Put request, tenant and run identities in protected analytical records or traces. Budget metric series by multiplying expected label cardinalities. Test that a new tenant cannot create new operational series.

## Before relying on metrics

- Verify that attempts and deliveries have separate identities. Reconcile counts after worker crashes, retries and replay. Track unmatched, unpriced and late events.
- Instrument clocks at user-visible boundaries. Verify histogram buckets and temporality match before merging. Report failed and timed-out requests beside latency.
- Keep coverage, stale results, unsupported workloads and absent telemetry visible. Validate sampling weights and minimum sample sizes before extrapolating.
- Reconcile currency, rate version, cache discounts and usage with provider records. Document fees omitted from token pricing.

## Before making release decisions

- Validate data lineage and prompt hashes. Review holdouts for leakage and evaluator bias. Preserve an independent approved reference and enforce access controls on policy changes.
- Test missing files, incompatible versions, network disruption and duplicate delivery. Fail closed when required release evidence is unavailable.
- Require explicit human responsibility for high-impact actions. Validate tool arguments and permissions on the tool service. Enforce idempotency before retrying writes.

## On call

1. Verify data arrival and time alignment. Separate stale evaluations from confirmed user impact.
2. Scope the affected model, workload, release and tenant through protected views. Check SLO burn, tool failures, retries and provider symptoms.
3. Compare recent changes with unaffected cohorts. Reproduce on approved cases and assess alternative explanations.
4. Use an authorized runbook for mitigation. Confirm recovery using fresh metrics and record the reviewer, timestamps and evidence.
5. Update case coverage, policy and operating procedures after review.

See the [deployment blueprint](enterprise_monitoring_blueprint.md) for service boundaries and technology alternatives.
