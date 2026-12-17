# Phase 8 — Quality regression detection

## What is the concept?

A regression is deterioration relative to a reviewed reference. This exercise pairs individual support cases from two [Phase 7 evaluations](../07_continuous_evaluation/README.md), checks the population and scoring contract, then applies an illustrative [JSON policy](quality_gate_policy.json). It also checks absolute requirements that can fail even when the candidate improves.

## Why is it required?

Traditional regression tests often assert one exact program output. Generative systems can return many valid answers, miss required evidence, abstain incorrectly or become too slow or expensive. Evaluate the requested contract and inspect which examples changed. An unchanged mean can hide a critical failure.

## How does it work?

### Explicit baseline approval

The baseline is a completed evaluation selected by a reviewer. The candidate is the proposed change. Completing an evaluation means every case was attempted. An empty model response can still count against coverage. Only a gate PASS makes a candidate eligible for the next step. Baseline replacement requires a separate approval with a reason. The CLI never approves runs or deploys anything.

The local manager appends UTC approval records with the evaluation ID, configuration and SHA-256 of the stored run. It refuses missing, partial, failed, empty or inconsistent references. Retrieval verifies the digest. A pinned ID must have previously been approved in the same store. The latest completed evaluation has no special status.

### Comparability and evidence

Compare dataset version and fingerprint, evaluator version, binary scoring contract, metric definitions, rate units, USD currency, latency units and source, execution mode and the set of expected IDs. Input order does not matter. Duplicate IDs are invalid. Legacy Phase 7 records without a methodology block use the original mock-only binary, fractional-rate, synthetic-ms and USD contract. Other methodologies require a separate implementation or re-evaluation.

Model, prompt, application, generation and retrieval changes are permitted and recorded. A changed workload or evaluator suppresses deltas. An interrupted run can share a methodology with its baseline while lacking enough evidence for a decision. Its raw deltas are descriptive only. The gate checks run integrity and sample size before interpreting thresholds.

### Metric interpretation

- Task success divides passes by planned cases. Quality pass rate divides passes by evaluated responses. Coverage divides evaluated responses by planned cases. Completion divides nonempty responses by attempts. Execution failure rate divides failed calls by attempts.
- Schema validity checks keys and types for evaluated structured cases. Evidence validity checks supporting IDs for evaluated reasoning and evidence cases. Abstention correctness uses evaluated abstention cases. A rule with zero applicable cases on both sides is skipped.
- Mean USD cost divides complete spend by attempted calls. Cost per success divides the same total, including failed execution spend, by passes. Incomplete pricing, unknown spend and zero denominators produce null. P95 is Phase 4 nearest-rank latency over attempted calls in synthetic milliseconds.
- Absolute change is candidate minus baseline. For fractions, multiply by 100 for percentage points. Relative change is 100 times the difference divided by baseline. A change from 80% to 84% is +4 percentage points and +5% relative. A zero baseline leaves relative change undefined.
- Lower cost, P95 and execution failure rate are preferable. Higher quality and coverage rates are preferable. The gate applies the relative cost ceiling to **mean cost per attempt**. Cost per successful task remains a separate diagnostic.

### Category and example analysis

Each category reports expected and evaluated sample counts on both sides. Category task success uses its own planned population. The example policy requires all three structured cases to pass. An evaluated pair is a stable pass, stable fail, regression or improvement. Execution failures are distinct from quality failures. Missing responses, unattempted cases and absent records receive explicit classifications. When neither side has a response, the pair is non-comparable. A missing record is an integrity problem even if the stored aggregate looks healthy.

### Policy and decision precedence

| Rule | Illustrative setting |
| --- | --- |
| Minimum evaluated examples on each side | 12 |
| Minimum evaluated examples per critical category on each side | 3 |
| Task success floor and maximum drop | 85% and 5 percentage points |
| Coverage and completion floors | 90% each |
| Evidence and abstention floors | 80% and 100% |
| Structured task success | 100% |
| Mean cost increase | Block above 25% |
| P95 increase | Warn above 10%, block above 25% |

Threshold equality passes. Every check carries its baseline and candidate values, threshold, result, severity and explanation. Missing required metrics and partial runs default to INCONCLUSIVE. The policy can explicitly make either condition blocking. An incompatible methodology or insufficient total sample prevents threshold testing. For comparable, sufficiently sampled runs, a confirmed blocking violation takes precedence over missing evidence. Otherwise missing mandatory evidence gives INCONCLUSIVE. Warnings alone allow PASS.

| Decision | Exit | Eligible |
| --- | ---: | --- |
| PASS | 0 | Yes |
| FAIL | 1 | No |
| INCONCLUSIVE or invalid input | 2 | No |

## Architecture and workflow

See the [six diagrams](architecture.md) for comparison, gate precedence, CI integration, approval and earlier-phase reuse.

## Implementation

Run from the repository root in the existing Python 3.12 environment. For a new checkout, use the [root installation instructions](../../README.md).

```sh
source .venv/bin/activate
python -m concepts.08_quality_regression.demo
python -m pytest -q
```

The demo writes synthetic runs and approvals under `.evaluation_runs/phase8/`. Use a dedicated demo store because the script deliberately exercises two explicit approvals. To reproduce the [sample output](sample_output.json) and check a pinned comparison, run

```sh
python -m concepts.08_quality_regression.demo --json > replay.json
BASE=$(python -c 'import json; print(json.load(open("replay.json"))["approvals"][0]["run_id"])')
CANDIDATE=$(python -c 'import json; print(json.load(open("replay.json"))["scenarios"]["critical"]["candidate_id"])')
python -m concepts.08_quality_regression.cli \
  --store .evaluation_runs/phase8 --baseline "$BASE" --candidate "$CANDIDATE" \
  --policy concepts/08_quality_regression/quality_gate_policy.json \
  --report critical-report.json
```

This example intentionally exits 1. Choose a fresh output path outside the store. The CLI refuses to overwrite an existing report. Use `--baseline approved` or omit it for the current approval. The demo's second approval changes that reference after all comparisons. Use the first ID from the same replay to reproduce the table. The CLI reads existing results only.

### Reading the sample

The original medium-model baseline passes 16/18. The prompt fixture fixes t15. The critical scenario also breaks the integer field in t04, leaving overall success at 16/18 while structured performance falls from 3/3 to 2/3. The cost fixture adds 200 input tokens per call. The latency and warning fixtures add 100 and 30 synthetic milliseconds respectively. The outage combines confirmed violations with unknown cost. The small-sample scenario deliberately requires 20 evaluated responses against the 18-case plan. Dataset v2 excludes classification and cannot be compared directly.

The default report includes approval history for this replay, scenario reports and a span count. The JSON preserves decimal costs as strings. IDs and timestamps change. Scores come from Phase 6 evaluating fictional responses. These results provide no evidence about a commercial model.

### Example GitHub Actions step

After installing dependencies and restoring a trusted store with approval records and the candidate, a workflow can use this step. Set the candidate ID through the workflow environment.

```yaml
- name: Evaluate candidate against approved reference
  run: |
    python -m concepts.08_quality_regression.cli \
      --store evaluation-artifacts --baseline approved \
      --candidate "$CANDIDATE_RUN_ID" --report "gate-$GITHUB_RUN_ID.json"
```

A nonzero exit stops the normal success path. Archive the report even on failure. Pin trusted policy and baseline artifacts outside unreviewed candidate changes. No actual workflow is installed here.

## Production considerations

Derive thresholds from user impact, risk tolerance and representative holdout data. Three examples are useful for explaining policy behavior but cannot establish statistical significance. Repeat nondeterministic executions, inspect paired changes and review critical regressions with domain experts. Correlate gate spans with evaluation history and operational telemetry to distinguish missing evidence, model failures and performance shifts. Keep run IDs on traces and out of metric labels.

## Trade-offs and known limitations

The single-writer local approval directory has no authentication, locking or tamper-proof audit trail. A digest detects changed files but cannot establish reviewer identity. Runs are trusted Phase 7 artifacts. This exercise has no live inference, statistical test suite, deployment engine or automatic rollback.

## Interview questions

[Ten questions and answers](interview_questions.md) cover policy design, evidence quality and production review.

## Key takeaways

Pin a reviewed reference, verify the comparison contract, inspect paired failures and require affirmative evidence before proceeding. Keep deployment decisions and reference approval separate.
