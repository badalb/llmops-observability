# Latency monitoring interview questions

1. **Why measure the root separately?** Its elapsed time includes orchestration gaps and overlapping work. Adding children can miss waits or count parallel time twice.

2. **Why use two clocks?** UTC aligns events across systems. A monotonic clock measures intervals without wall-clock corrections.

3. **Why can the first chunk arrive before the first content?** Metadata and empty frames may arrive first. Measure useful content separately and reserve TTFT for token-level evidence.

4. **How do you compute post-first-token throughput?** Divide N minus one by elapsed seconds between the first and final tokens. A single token has no interval to measure.

5. **Why might first content slow down while decode speed stays stable?** Investigate provider queues, connection setup, prompt growth and prefix cache misses before changing output limits.

6. **What does a stable median with rising P99 suggest?** A subset of requests may be queueing, retrying or hitting a slow dependency. Compare tail traces with typical requests using matching model and workload groups.

7. **Which parallel branch should you optimize?** Find the branch delaying the join. Improving a branch that already finishes earlier may leave request latency unchanged.

8. **Why can retries undermine an SLO despite improving success rates?** Failed attempts and backoff consume the original deadline and can amplify load. Compare success within the target time against eventual success.

9. **Can you average per-instance P95 values?** No. Quantiles discard distribution information. Combine compatible histogram counts over the same window before computing the fleet percentile.

10. **How would you diagnose a streaming incident with healthy server spans?** Compare provider arrival, proxy flush, client receipt and rendering milestones. Inspect buffering, backpressure and interrupted streams. Keep partial observations separate from successful completion metrics.
