# Production monitoring interview questions

1. **How can an endpoint stay healthy while users receive poor answers?** A successful transport response can contain unsupported claims. Track evidence validity and task success beside availability.
2. **How do an SLI, SLO and SLA differ?** The indicator measures behavior, the objective specifies a target, and the agreement defines a commitment and consequences.
3. **What qualifies as a good completion event?** Define the boundary explicitly. This exercise counts terminal responses including returned errors and tracks failures separately. A stricter user-facing SLI could require success within a deadline.
4. **Why report evaluation coverage?** A biased or stale subset can look perfect when difficult requests go unscored. Track selection, scoring and freshness independently.
5. **How do you compute a fleet P95?** Merge compatible histogram counts across instances or pool raw samples, then estimate the quantile. Per-instance quantiles lose population information.
6. **What does a 5× burn rate mean?** Observed bad events occur at five times the allowed fraction. How long the budget lasts depends on the remaining allowance and traffic.
7. **Can a P95 target directly produce an event budget?** No. Define an eligible population and count requests completed under a specific latency deadline.
8. **How do you handle zero permitted failures?** Keep the signed remaining count. Percentage consumption is undefined when the discrete allowance is zero. Any failure exceeds that allowance.
9. **What should missing metrics do to an active incident?** Retain the incident, interrupt recovery confirmation and signal missing evidence separately.
10. **Why separate alert state from service health?** Immediate measurements support diagnosis while sustained activation and recovery reduce notification noise.
11. **How do you investigate a cost spike?** Verify usage completeness, model and pricing versions, retry rates, cache breakdown and input growth before comparing spend.
12. **How do you expose tenant outliers safely?** Keep scoped events in protected storage and authorize analytical queries. Avoid tenant identifiers in unrestricted metric series.
13. **Why can an agent dashboard double-count spend?** Child costs can appear in both leaf records and parent rollups. Aggregate each unique execution once.
14. **How would you distinguish a prompt issue from a retrieval issue?** Replay matched inputs with each configuration varied independently. Inspect evidence coverage and compare unaffected cohorts.
15. **How should critical security signals be routed?** Use verified, sanitized events and an immediate scoped alert with a clear owner. Preserve restricted evidence for investigation and separate synthetic drills from actual incidents.
