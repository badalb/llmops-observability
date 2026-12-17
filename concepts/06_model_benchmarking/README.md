# Phase 6 — LLM model benchmarking

## What is model benchmarking?

A benchmark runs a fixed workload against several model configurations and scores the same outcomes for each. This exercise uses fictional technical support tickets and controlled response fixtures. Its results illustrate accounting and selection mechanics only. They say nothing about commercial models.

## Why is it required?

The cheapest call may fail a critical workflow. A high task score can come with unacceptable tail latency. Comparing the whole workload, including failed calls, makes those trade-offs visible before choosing a candidate.

## How does it work?

### Golden dataset and controls

[Dataset v1](datasets/golden_dataset_v1.json) has 18 fictional cases. Each of six categories has one easy, one medium and one hard item. Each case includes a unique ID, instruction, expected JSON and scoring rule. The adapters receive the instruction and ID without the reference output. Fixed mock predictions are keyed by ID. Changing a label changes scoring without changing predictions.

The frozen configuration pins the model list, example and call limits, temperature 0 and maximum 128 output tokens. Every model receives the same ordered prefix of the dataset. Its length is the smallest of the dataset size, example cap and whole rounds affordable under the call cap. For example, eight calls across three models allow two cases per model. The two remaining calls stay unused.

The report records a run UUID, dataset version and digest, prompt version 1.0 and per-model Phase 5 prompt digest. The prompt body is shared. Its hash varies because the model identifier participates in hashing. A fixed March 2025 timestamp selects illustrative rates for mock events. Run IDs and trace IDs change on replay.

### Deterministic evaluation

| Category | Pass condition |
| --- | --- |
| Classification | Exact case-sensitive label in the requested object |
| Extraction | All requested fields have the expected types and values. Extra fields are permitted. |
| Reasoning | Correct conclusion and exact supporting evidence IDs |
| Structured | Exact keys, values and JSON types. A number cannot replace a boolean. |
| Evidence | Exact evidence IDs in any order, with no extra or repeated IDs |
| Abstention | Explicit JSON object with abstain set to true |

All rules require a JSON object. Scores are binary. A failed execution, missing response, malformed JSON or wrong answer scores zero. A missing response is never a valid abstention. For open-ended explanations, use a calibrated human rubric. An LLM judge may support broader review but can favor verbosity, position or its own model family. Check agreement against blinded human labels and track judge version drift.

### Denominators and missing data

- **Expected** counts the scheduled examples for each model or category. Each has exactly one attempt. Completed, failed and missing are mutually exclusive. Completed means a non-empty response arrived, including incorrect answers.
- **Completion rate** divides completed by expected. **Task success rate** divides passing responses by expected. Average score includes zeros for failed and missing attempts.
- **Tokens** sum known usage. Unknown usage and unpriced records have separate counts. Known USD cost includes any priced failed or empty attempts. Check `cost_complete` before interpreting a subtotal.
- **Average cost** divides complete spend by all attempts. **Cost per successful task** divides that same spend by passes. Both ratios are null for incomplete spend. Zero passes leaves cost per success undefined. Money is serialized as decimal strings.
- **Latency** includes every attempt, using Phase 4 nearest-rank percentiles. Mock durations are synthetic. Live elapsed times use a monotonic clock around the SDK call. With 18 observations P95 and P99 both select the maximum. Empty groups have null rates and timings.

## Architecture and workflow

See [four diagrams](architecture.md) for execution, evaluation, selection and integration. The selector requires at least 85% task success and 90% completion, P95 at most 300 ms and mean spend at most USD 0.001 per attempt. It rejects incomplete metrics, then minimizes mean cost with lexical model ID as the tie-breaker. Pass a different frozen `Constraints` instance to `run` to change policy.

A candidate dominates another if it is at least as good on success, average cost and P95 and strictly better on one. The Pareto frontier contains all undominated comparable candidates before business constraints. Completion is a separate eligibility threshold. No routing or deployment action follows selection.

## Implementation

### Offline mock execution

Use the existing Python 3.12 environment or run setup from the repository root.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m concepts.06_model_benchmarking.demo
python -m concepts.06_model_benchmarking.demo --json > concepts/06_model_benchmarking/sample_output.json
python -m pytest -q
```

Use repeated `--model` flags to select a subset. Without `--live`, the CLI ignores live credentials and settings.

### Optional live execution

Live calls send the fictional instructions to OpenAI and may incur charges. Supply a valid `OPENAI_API_KEY` privately through the environment or ignored root `.env`. Set `OPENAI_MODEL` to an accessible model supporting Chat Completions, JSON object output, temperature and a completion token cap. The shell example expects that identifier in the shell environment.

```sh
LLM_EXECUTION_MODE=live python -m concepts.06_model_benchmarking.demo --live \
  --model "${OPENAI_MODEL:?Set an explicit model ID}" --max-examples 2 --max-calls 2
```

Both the live flag and live configuration are required. Specify each model explicitly and provide both limits. The SDK uses a 30-second timeout and zero retries. The adapter checks for a nonblank key locally. The provider validates credentials during the bounded request. Errors become failed attempts without printing provider exception details. Never use live execution in tests.

The catalog contains only fictional rates. Live attempts with usage are unpriced and cannot pass the cost constraint. A missing usage report remains unknown. Full JSON includes model responses, so protect live artifacts separately from telemetry.

### Reading the sample

The [mock report](sample_output.json) groups attempts by model and by category within each model. Each attempt includes the response, evaluation, timing and Phase 3 cost record. The original Phase 2 usage is under `cost.event.usage`. The run configuration applies to all attempts.

| Fixture | Passed | Completed | Known USD | P95 ms |
| --- | ---: | ---: | ---: | ---: |
| mock-small | 12/18 | 16/18 | 0.005322 | 152 |
| mock-medium | 16/18 | 17/18 | 0.012732 | 232 |
| mock-large | 18/18 | 18/18 | 0.037350 | 392 |

Small fails extraction t14 and returns no content for abstention t12. Medium misses evidence t17 and gives incomplete support for reasoning t15. Large passes all controlled cases. All three are Pareto-optimal. Only medium meets the default constraints. A separate 1 ms P95 ceiling leaves no eligible model.

## Production considerations

Repeat live trials across time windows, randomize model order and record provider snapshots, regions and concurrency. Temperature zero alone cannot guarantee reproducibility. Use paired comparisons on the same cases and quantify uncertainty. Inspect category failures before applying a traffic-weighted score. Maintain an untouched holdout and rotate examples to reduce tuning bias and leakage.

Offline fixtures isolate evaluation logic. An online study would require consent, redaction, representative traffic, monitoring and a rollback plan. Correlate model and prompt versions with quality, usage, cost and latency on the same attempt span. Keep run IDs and trace IDs out of metric labels.

## Trade-offs and known limitations

The balanced sample is too small to estimate real-world reliability or tail distributions. Fixture behavior is deliberately authored. A new dataset needs corresponding mock fixtures. There is no production router, automated deployment gate, live pricing, human review service or statistical testing framework.

## Interview questions

[Ten questions and answers](interview_questions.md) cover evaluation design, failure accounting and model selection.

## Key takeaways

Preserve the denominator, make incomplete costs visible and apply hard constraints before minimizing cost. A frontier describes trade-offs. A deployment decision also needs representative evidence and business policy.
