# Phase 3 — LLM cost monitoring

## What is LLM cost monitoring?

Cost monitoring connects each model execution to the rate in effect when it ran. A cost record keeps the immutable [Phase 2 event](../02_token_monitoring/token_usage.py), its identifiers and UTC timestamp together with the provider, rate version, currency, components and calculation status.

## Why is it required?

Two calls with identical token counts can cost different amounts. A model change, a cache hit or a new rate can explain the difference. Tracking attempts also exposes failed work that a count of successful requests would miss.

## How does it work?

### Token-based cost and cached inputs

Each rate in the [fictional catalog](pricing_catalog.json) is per million tokens. For the large model in attempt a2, the provider reports 1,000 input tokens including 400 cached, and 100 output tokens including 30 reasoning tokens.

| Component | Calculation | Illustrative USD |
| --- | --- | ---: |
| Regular input | (1,000 − 400) × 10 / 1,000,000 | 0.0060 |
| Cached input | 400 × 2 / 1,000,000 | 0.0008 |
| Output | 100 × 30 / 1,000,000 | 0.0030 |
| Total | Sum of three components | 0.0098 |

The cache saved USD 0.0032 relative to regular input pricing. Reasoning tokens are already included in output. Rates enter Python as Decimal values from strings. Execution costs retain fractional cents. JSON represents money as decimal strings. Averages use the active Decimal context.

### Pricing registry and versioning

Select the latest effective timestamp at or before execution for the provider and model. Dates require time zones. The registry rejects negative or nonfinite rates, conflicting effective times and reused versions for a provider/model pair. Retain earlier entries when adding new rates. A replay before the first rate has no applicable price.

| Status | Interpretation |
| --- | --- |
| calculated | Simulated provider usage with an explicit cached count, priced using the configured catalog. The invoice may differ. |
| estimated | Estimated tokens or missing cache detail. Missing cache detail assumes all input was regular. |
| unknown | No usable token counts. This takes precedence if pricing is also absent. |
| unpriced | Known counts with no matching price. |

Only the first two contribute to known totals and average cost per priced attempt. A group with no priced attempts has an empty amounts map. Each currency has its own subtotals.

## Architecture and workflow

[Four diagrams](architecture.md) cover pricing, event processing, operational telemetry and budgets. Each view groups the same ledger by request, tenant, model, operation or pricing version. Avoid adding these overlapping views together. The ledger accepts a provider alongside each Phase 2 event. Replaying an event ID returns its original cost. A genuine retry receives a new event and attempt ID.

## Implementation

From the repository root with Python 3.12, reuse the existing virtual environment or create one first.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m concepts.03_cost_monitoring.demo
python -m concepts.03_cost_monitoring.demo --json > concepts/03_cost_monitoring/sample_output.json
python -m pytest -q
```

The workload always runs offline. The [sample](sample_output.json) contains seven unique events and one ignored delivery. Trace IDs vary. The small model's 100 input and 20 output tokens cost USD 0.00016 on January 31 and USD 0.00032 on February 1. The failed extraction and retry each incur the latter amount. Request r3 contains an interrupted stream and an unpriced model.

### Reading budgets

The budget window is the entire replay. At 80% of the limit the monitor warns. At 100% it reports the limit reached or exceeded. Both thresholds are configurable. The primary status uses calculated costs. A second status includes estimates. Percentages for estimates show the incremental share of the limit.

Alpha reaches 83% with incomplete coverage. Beta reaches 128% on calculated costs and another 520% from estimated usage. The monitor only reports exposure. It never blocks requests or changes routing.

### Cost per successful business outcome

Divide all attributable workflow costs, including failures and retries, by the number of distinct successful business outcomes in the same period. For one successful extraction after two attempts, the extraction cost per success is USD 0.00064. Exclude unrelated summarization. With no successes the ratio is undefined. Report unresolved costs alongside the ratio.

## Production considerations

Use durable event identity, auditable pricing versions and invoice reconciliation. Keep prompts, credentials and sensitive tenant attributes out of traces. Restrict ledger access. The demo sends only custom `app.cost.*` attributes to an in-memory span exporter. Traces can be sampled or dropped.

## Trade-offs and known limitations

The ledger is single-process, first delivery wins, and aggregation scans memory. Restarting loses deduplication history. The example assumes globally unique event and request IDs, one mock provider and a fixed reporting window. No corrections, currency conversion, enforcement or invoicing are implemented. Tool calls, embeddings, storage, taxes and other provider-specific fees may require separate pricing.

## Interview questions

[Ten questions and answers](interview_questions.md) cover calculation, architecture and failure recovery.

## Key takeaways

Price each attempt at execution time, preserve uncertainty, isolate currencies and distinguish calculated spend from the amount ultimately invoiced.
