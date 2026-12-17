# LLM tracing interview questions

1. **What distinguishes a trace from a span?** A trace groups one request's operations. Each span measures a single operation and carries its own ID, attributes and status.

2. **How do you identify siblings?** Match the trace ID and parent span ID. Siblings have distinct span IDs and can overlap in time.

3. **Why trace retrieval separately from generation?** A slow index query and a slow model need different remedies. Separate durations narrow the investigation.

4. **How can you diagnose large prompts without recording them?** Compare context length, retrieved count and input tokens by model. Treat estimates separately from provider usage.

5. **Why can a successful span say UNSET?** Normal completion leaves the default SDK status unchanged. Use a separate business outcome when a completed operation can still return an unacceptable answer.

6. **Why do two ERROR spans have one exception event?** The child records the originating exception. Propagation also fails the request. Suppressing the root event avoids recording the same exception twice.

7. **Why might a downstream service start a new trace?** A proxy may drop trace headers or a worker may lose active context. Check injection, transport and extraction before creating the downstream span.

8. **Can child durations exceed root duration in aggregate?** Yes. Parallel calls overlap. Inspect the critical path and gaps, including queue waits, before optimizing the longest individual operation.

9. **How would you retain rare failures at high volume?** Tail sampling can retain errors after observing outcomes, at a buffering and routing cost. Head sampling is cheaper but can discard a failure before it occurs.

10. **What if the telemetry backend fails during peak traffic?** Bound queues and retries, export asynchronously and alert on drops. Preserve request availability and use independent service metrics to detect gaps in trace coverage.
