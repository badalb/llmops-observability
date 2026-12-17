# Model benchmarking interview questions

1. **What makes a dataset golden?** Each version fixes representative inputs, reviewed reference answers and explicit scoring rules. Keep a holdout separate from development cases.

2. **How do you keep a comparison fair?** Use the same examples, prompt instructions, generation budget and scoring policy. Track model-specific configuration differences.

3. **Why separate completion from task success?** A malformed or incorrect answer can arrive successfully. Counting only returned answers hides availability failures.

4. **How do you evaluate evidence-based reasoning?** Check the structured conclusion and supporting identifiers. Human review can assess ambiguity or unsupported reasoning beyond the schema.

5. **How should abstention be scored?** Require an explicit abstention on insufficient-evidence tasks. A timeout or empty answer is an execution problem.

6. **Why include failed attempts in cost per success?** They consume resources in pursuit of the same outcomes. Divide all known complete spend by successes and suppress the ratio if costs are incomplete.

7. **Why might P95 equal P99?** Nearest-rank percentiles can select the same observation in small datasets. Collect more representative trials before making a tail-latency commitment.

8. **How do you manage judge bias?** Blind model identity, randomize response order, calibrate against domain reviewers and monitor disagreement after judge upgrades.

9. **Does Pareto optimality guarantee deployment eligibility?** No. A candidate may trade higher quality for latency beyond a hard deadline. Apply explicit constraints and allow an empty result.

10. **A model wins offline and loses online. What do you investigate?** Check workload mix, leaked examples, prompt and model drift, traffic concurrency, tool availability and failure handling. Compare like-for-like cohorts before changing policy.
