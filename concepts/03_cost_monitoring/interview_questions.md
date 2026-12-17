# Cost monitoring interview questions

1. **Why can equal token totals produce different costs?** Input, cached input and output rates can differ. Model and execution date also influence the applicable rate.

2. **How do you avoid double-counting breakdowns?** Subtract cached tokens from input before applying the regular rate. Charge reasoning tokens only through the inclusive output count.

3. **Why use Decimal?** Decimal strings preserve base-ten rates without a binary float conversion. Rounding each small execution to cents can erase an entire workload's cost.

4. **What if the cache breakdown is absent?** Mark the record estimated and disclose the assumption of regular pricing for all input. A reported zero cache count is stronger evidence.

5. **How do you price a late event?** Select the last applicable rate at execution time and persist its version. Flag a missing match for review.

6. **Why count failed retries?** Provider work may already have consumed tokens. Count distinct execution attempts and deduplicate repeated deliveries by stable event ID.

7. **What happens after a crash between ledger commit and offset commit?** Kafka may replay the event. Enforce a unique event key and apply aggregate increments only with a successful insert.

8. **Can a green budget dashboard guarantee capacity?** No. Consumer lag, unresolved pricing and interrupted calls obscure spend. Show coverage and freshness alongside threshold status.

9. **How should a shared workflow be charged across tenants?** Attribute direct usage to its owner and allocate shared costs using an agreed measurable driver. Keep currencies separate unless a documented exchange rate and date are available.

10. **How would you investigate a provider invoice discrepancy?** Align time windows, currencies and contract versions. Compare usage counts, retries and missing reports before checking credits, fees, taxes and rounding. Preserve corrections as audited adjustments.
