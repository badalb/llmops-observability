# Phase 7 — Continuous evaluation

## What is continuous evaluation?

Continuous evaluation repeats a defined quality check over time. A benchmark compares candidates on a workload. This exercise uses the [Phase 6 benchmark](../06_model_benchmarking/README.md) repeatedly for one fictional model, preserving the configuration and outcomes that explain each observation.

## Why traditional monitoring is insufficient

A fast, inexpensive response can cite the wrong evidence. Conversely, a system that drops difficult questions can appear excellent when scored only on returned answers. Inspect quality, coverage and execution reliability together. In the outage replay every evaluated response passes, yet three of eighteen planned tasks remain unsolved.

## How does it work?

### Configuration, triggers and orchestration

A frozen configuration binds a configuration ID to the dataset version and SHA-256 fingerprint, evaluator, application, prompt, model, generation settings, optional retrieval ID, trigger, mode and optional case limit. The orchestrator verifies the fingerprint before executing. A limit defines a smaller planned prefix. A simulated interruption leaves the original plan intact.

Manual, scheduled, deployment, prompt change and knowledge base update triggers are metadata. One invocation replays eight scenarios without a scheduler. Each run gets a fresh UUID, UTC start and finish times, an ordered case list and a configuration snapshot. A completed run attempted the entire plan, even if some model calls failed. A partial run attempted a nonempty prefix. A failed run stopped before any attempt. Finish time records termination for every status.

The mock adapter reuses Phase 6 predictions. Prompt 1.1 adds an evidence instruction and a controlled fixture supplies the complete evidence list for t15. The deployment fixture returns incompatible fields for t04 and t10 and adds 40 synthetic ms per call. The outage fixture fails t01 and t02 with unknown usage. Phase 6 scores the actual fixture responses. These are controlled demonstrations without evidence of real model improvement or causality.

### Evaluation coverage and denominators

Let N be planned examples, A attempted, E nonempty responses evaluated and P passing responses. The deterministic evaluator scores every nonempty response, including malformed JSON.

| Metric | Definition |
| --- | --- |
| Task success | P / N, including all failures and unattempted cases in N |
| Coverage | E / N |
| Quality pass rate | P / E |
| Completion | E / A, the Phase 6 nonempty response rate |
| Average score | Sum of Phase 6 binary scores / A. Failed calls and empty responses score zero. Unattempted cases receive no score. |
| Schema validity | Correct keys and field types / evaluated structured cases. Field values affect task success separately. |
| Evidence validity | Correct evidence ID sets / evaluated reasoning and evidence cases. The conclusion is scored separately by the task evaluator. |
| Abstention correctness | Explicit correct abstentions / evaluated abstention cases |
| Tokens and USD | Sum of known attempt usage and costs, including unsuccessful calls with reported usage. Unknown usage and unpriced counts accompany the subtotal. |
| Mean and P50/P95/P99 latency | All attempted calls, including failures, using Phase 4 nearest-rank percentiles in synthetic ms |

Diagnostics include applicable and evaluated counts. Category summaries recompute metrics within each category. Zero denominators yield null. No known costs or tokens also yields null. A cost subtotal is incomplete if any planned call is unattempted, unknown or unpriced.

The mutually exclusive accounting identity is **N = passes + failed quality checks + execution failures + missing evaluations**. Missing evaluations include empty responses and unattempted cases. Execution failures are counted separately. A missing response never qualifies as an abstention.

### Historical evaluation analysis

The store writes immutable JSON snapshots. Each includes individual outcomes, usage, cost, timing and prompt hash where available. The file excludes raw prompts and responses. A repeated identical save is idempotent. Conflicting content under the same run ID is rejected. In Python, use `store.history(model="mock-medium", prompt_version="1.1", dataset_version="v1")`, `store.load(run_id)` and `store.latest_completed()`. History sorts by start time and latest completed uses finish time.

Compare completed runs only when dataset version, content fingerprint, evaluator version, execution mode and ordered planned IDs match. Changes to model, prompt, generation settings, retrieval or application are listed separately. Trigger and run identity do not change scoring methodology. Descriptive changes are later minus earlier, with rates expressed as fractions. Missing measurements and incomplete cost comparisons yield null. Coverage changes can change the population behind conditional quality rates.

The demonstration derives v2 by removing the three classification cases from v1. Its case mix and fingerprint differ. Keep it in history and start a new comparison series. Maintain a fixed reference set alongside refreshed examples to investigate dataset drift without conflating methodology and application changes.

## Architecture and workflow

[Seven diagrams](architecture.md) cover the local replay, persistence, historical comparisons, sampling and a possible asynchronous deployment.

## Implementation

From the repository root use the existing Python 3.12 environment or run setup first.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m concepts.07_continuous_evaluation.demo
python -m pytest -q
```

Each invocation appends eight run files to ignored `.evaluation_runs/`. Use `--store PATH` to isolate a history. The console and JSON reports cover only the current replay. To refresh the [sample report](sample_output.json), run

```sh
python -m concepts.07_continuous_evaluation.demo --json > concepts/07_continuous_evaluation/sample_output.json
```

### Reading the sample

Baseline and repeat pass 16/18. The prompt fixture passes 17/18. The deployment passes 15/18 after two schema failures. The outage also passes 15/18, but for different reasons. The partial replay evaluates 8/18 and the failed replay evaluates none. The final v2 run passes 14/15 and is excluded from v1 deltas. IDs and timestamps vary. Mock predictions, synthetic timings and sample membership are repeatable.

### Offline and online evaluation

Offline evaluation uses known labels and controlled versioned fixtures. Online evaluation samples real workloads where labels may be delayed or unavailable. The demo hashes 12,000 fictional request identifiers, 2,000 per category. A SHA-256 prefix selects a stable cohort under each percentage threshold. The default is 5%, reasoning overrides it to 15%, and high-risk abstention gets a 50% minimum. Observed proportions approach targets over large populations. Oversampling changes the sample mix. Report strata separately or weight back to production proportions. Never infer fleet quality from the raw oversampled mean.

## Production considerations

- **Calibration.** Deterministic rules work for explicit fields and evidence IDs. For ambiguous cases use independent human reviewers, adjudicate disagreements and retain a calibration set. An LLM judge can assist at scale but may favor verbosity or model family. Compare agreement with blinded human labels, version the judge and rubric, and recalibrate after changes.
- **Cost.** Budget for model replays, worker capacity, reviewer time and any judge calls. Track cost per evaluated example alongside coverage. The mock catalog represents inference only.
- **Observability.** Run spans link configuration and quality to attempt-level token, cost and latency data. Span attributes exclude input and response text. Keep run and request IDs out of metric labels. A trace may be sampled, so use persisted results for historical analytics.

## Trade-offs and known limitations

Local JSON files require a filesystem supporting hard links. Publication prevents replacement but does not coordinate multiple workers, guarantee directory durability after power loss or provide a transactional history snapshot. Listing reads all files. A real process crash before publication can leave no run record. Partial and failed examples use deliberate interruption points. There is no scheduler, live inference, Kafka, judge service, regression gate or deployment action.

## Interview questions

[Ten questions and answers](interview_questions.md) cover coverage, reliability, comparability, sampling and failure recovery.

## Key takeaways

Keep the original denominator, retain incomplete runs and compare only compatible evaluation methods. Use operational signals to explain changes before drawing conclusions from a quality score.
