# Quality regression interview questions

1. **Why approve a baseline explicitly?** The newest evaluation can be incomplete or experimental. Pinning a reviewed run lets investigators replay the decision.
2. **How can unchanged accuracy hide a regression?** An improved answer can offset a lost critical case. Compare category rates and paired outcomes.
3. **How does a five-point drop differ from a five-percent drop?** Moving from 80% to 75% loses five percentage points and 6.25% relative to the original rate.
4. **What if baseline cost is zero?** Relative change is undefined. Retain absolute spend and apply the configured missing-evidence policy.
5. **Why check coverage alongside quality?** Dropping difficult requests can inflate conditional pass rates. Use all expected examples for task success.
6. **Can two differently named models be compared?** Yes, if the planned examples, scoring method, execution conditions and metric units match. Record model identity as an intentional change.
7. **Why have three decisions?** A confirmed violation and an invalid comparison require different remediation. Both prevent proceeding until resolved.
8. **What happens when cost is unknown and quality fails?** A confirmed blocking quality violation takes precedence on a valid comparison. Preserve the cost gap in the report.
9. **How would you test a small observed improvement?** Use an untouched representative holdout, repeated executions and paired uncertainty estimates. Review discordant examples and sample sizes before claiming significance.
10. **Why keep canary monitoring after an offline pass?** Real traffic can differ in context length, workload and dependency behavior. Monitor the rollout and reserve rollback for a separate authorized process.
