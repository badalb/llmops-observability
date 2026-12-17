# Prompt versioning interview questions

1. **Why version prompts separately from application code?** Prompt changes can alter behavior independently of a binary release. An explicit artifact reference lets operators identify and restore the deployed contract.

2. **What distinguishes a version from an alias?** A version identifies immutable content. An alias points an environment at a registered version and can move as releases change.

3. **Why include generation settings in the digest?** A model, temperature or output limit change can alter responses even when template text is unchanged.

4. **Can a hash reproduce an answer?** It verifies artifact identity. Reproduction also depends on inputs, model snapshot, sampling, retrieved context and external state.

5. **Does literal substitution prevent prompt injection?** It prevents recursive template evaluation. A model can still interpret malicious evidence as instructions. Restrict tool privileges and validate outputs.

6. **Why might a 10% canary receive 93 of 1,000 sessions?** A deterministic hash threshold selects a cohort without enforcing an exact count. Session traffic volumes may also differ.

7. **How do you avoid switching variants mid-conversation?** Use a stable session key and pin the resolved revision for the conversation if configuration changes must not affect it.

8. **Two operators promote concurrently. How do you prevent lost updates?** Compare the expected alias revision with the current one and commit the alias change and audit event atomically. Require a new review after a conflict.

9. **Why might rollback leave some traffic on the candidate?** Stale alias caches, active canary policies and in-flight sessions can retain it. Reset routing, invalidate caches and inspect resolved-version traces across workers.

10. **How would you investigate a latency increase after promotion?** Compare cohorts by resolved digest, model, input and output lengths, retry rate and stage timings. Check workload mix and provider changes before attributing causality to a prompt.
