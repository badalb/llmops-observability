# Agent observability interview questions

1. **What does a model span miss?** It cannot explain the complete tool sequence, authorization, state transitions or delegated work. Correlate spans under a task and agent run.
2. **What should a decision event contain?** Record the selected action, policy outcome, safe result counts and termination code. Exclude private reasoning and raw evidence.
3. **How do you distinguish a denied action from a failed tool?** A denial has an authorization record and no tool execution. A failed attempt has a duration and sanitized failure category.
4. **What makes a retry safe?** Require an allowed transient failure, remaining budget, renewed authorization and idempotency for operations with side effects.
5. **How do you distinguish a loop from useful repetition?** Compare canonical actions, results and meaningful state. A new cursor or newly processed evidence can justify another call.
6. **Why can a token cap be exceeded?** Output length is uncertain before execution. Reserve conservatively, record actual usage, stop further calls after overshoot and reconcile late reports.
7. **How do you avoid counting child costs twice?** Sum unique leaf usage records once across the task. Keep parent totals as derived views. Deduplicate deliveries without collapsing genuine retries.
8. **How do you trace an asynchronous child?** Propagate task identity and initiating context through approved metadata. Use a span link when the worker has a separate lifetime and trace.
9. **Can a correct result fail trajectory evaluation?** Yes. The agent may make redundant calls or violate a permission boundary. Score business success and path compliance independently.
10. **Why might a trace dashboard understate spend?** Sampling, exporter drops and worker restarts can lose spans. Reconcile durable usage events against provider records and monitor unknown usage separately.
