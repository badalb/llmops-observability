# Continuous evaluation interview questions

1. **Why repeat an offline benchmark?** Repeated runs reveal changes across releases and provide a stable reference alongside changing production traffic.

2. **How can quality reach 100% while task success falls?** Conditional quality excludes responses that were never evaluated. Inspect coverage, failures and missing cases against the planned population.

3. **Can a completed run contain failed executions?** Yes. Completion of the plan means every example was attempted. Individual calls may fail or return unusable output.

4. **How should an interrupted run be stored?** Preserve the planned IDs, attempted outcomes and unattempted cases. Mark the run partial and exclude it from completed-run comparisons.

5. **Why fingerprint a versioned dataset?** A label can be reused after content changes. Comparing both digest and ordered case selection detects silent edits and different subsets.

6. **What changes require a fresh baseline?** Different scoring rules, dataset contents or populations can move scores without any application change. Re-evaluate both application versions under the same method.

7. **How do you calibrate an LLM judge?** Compare against independently labeled human examples, inspect disagreement by category and rerun calibration after model or rubric changes.

8. **Why oversample high-risk requests?** More observations expose rare failure modes. Track inclusion probabilities to correct population estimates and report category-level coverage.

9. **How do you handle a Kafka worker crash after persistence?** Save under a stable evaluation identity before committing offsets. A replay should find the existing record and avoid double counting.

10. **A release appears cheaper while quality is stable. What would you check?** Look for missing usage, changed coverage, retries and workload drift. Compare complete costs and like-for-like tasks before attributing savings to the release.
