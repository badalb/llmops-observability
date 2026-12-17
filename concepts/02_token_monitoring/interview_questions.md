# Token monitoring interview questions

1. **How do you normalize a response with 100 input, 40 cached, 30 output and 10 reasoning tokens?** Record 130 total. Cached and reasoning counts describe subsets of input and output respectively.

2. **Why estimate before execution?** It helps plan context size and reserve output capacity. A character heuristic misses tokenizer, language and message framing differences.

3. **What happens when actual usage arrives after estimation?** Prefer reported usage for the same attempt. Replace a provisional estimate in derived aggregates and preserve its audit history.

4. **Why track both request and attempt IDs?** Requests capture application behavior. Attempts reveal fan-out and retries within a request.

5. **How do you distinguish a retry from a duplicate?** A redelivery retains its event ID. A new provider execution needs a distinct attempt and event, even when the input is unchanged.

6. **A stream disconnects after several chunks. Is the output count zero?** No. Preserve unknown usage when the final report is missing and partial text cannot establish provider consumption. Reconcile later.

7. **How should an average handle missing usage?** Divide known totals by known calls. Report missing coverage separately because failures may disproportionately affect long responses.

8. **How do you prevent cross-tenant attribution errors?** Derive tenant identity from trusted authentication, carry it into background jobs and retries, and scope report access by tenant.

9. **A Kafka consumer crashes after writing but before committing its offset. What prevents inflated usage?** Enforce unique event IDs in durable storage. Apply aggregate increments atomically with successful inserts so replay is harmless.

10. **Why can a dashboard disagree with the ledger?** Sampling, dropped telemetry, delayed ingestion and different time windows can all contribute. Compare freshness and source filters, then reconcile durable attempt records. Keep high-cardinality identifiers out of metric labels.
