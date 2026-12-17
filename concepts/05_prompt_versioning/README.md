# Phase 5 — Prompt versioning and lifecycle management

## What is the concept?

A prompt revision binds system and user templates to a variable contract, a model identifier and generation settings. The registry addresses an immutable revision by name and version. An environment alias selects which revision to use for new requests.

## Why is it required?

A change to system instructions or an output limit can change behavior without changing application code. Recording the resolved revision lets an engineer investigate a request even after production has moved on. An explicit prior revision also makes a rollback possible.

## How does it work?

### Authoring and registration

The [JSON artifacts](prompts/) describe a fictional incident root cause analysis (RCA) workflow. All use the fictional model `mock-rca` and temperature 0.2.

| Version | Instruction change | Output limit |
| --- | --- | ---: |
| 1.0 | Summarize and suggest possible causes | 512 |
| 1.1 | Separate observations from hypotheses and cite evidence | 512 |
| 1.2 | Also identify gaps and suggest verification | 768 |

The registry loads JSON files, validates major.minor identifiers and timezone-aware timestamps, and normalizes creation times to UTC. Frozen records, a frozen generation configuration and a sorted variable tuple prevent nested mutation. Duplicate and conflicting registrations both fail. Retrieval requires an explicit version. Registering a new revision leaves the deployed aliases unchanged.

### Content identity and reproducibility

SHA-256 covers a UTF-8 JSON object containing exactly these keys:

- `system_template` and `user_template`, including whitespace
- `required_variables`, sorted by name
- `model`
- `generation` containing `temperature` normalized to a float and `max_output_tokens` as an integer

The serializer sorts object keys recursively, uses compact comma and colon separators and preserves Unicode without ASCII escaping. Name, version, description, creation timestamp, environment and runtime inputs are excluded. An identical revision body can therefore have the same digest under different release metadata.

The hash identifies the configured artifact. It cannot reproduce provider-side model changes, sampling, retrieved evidence, tool outputs or runtime inputs. A checksum alone does not authenticate an author.

### Template rendering

Each placeholder is a single ASCII identifier in braces, such as `{incident_summary}`. The allowed names must match the union of fields in both templates. This exercise requires `incident_summary`, `retrieved_evidence` and `investigation_question`. Missing names, extra names and non-string values fail before substitution. Attribute access, indexing, expressions, format codes, nested fields and literal template braces are unsupported.

A single regex callback inserts values literally, even if they contain braces or backslashes. Supplied data cannot run Python code through this renderer. A model may still follow hostile instructions inside evidence. Use trust boundaries, restricted tools and output checks to mitigate prompt injection.

## Architecture and workflow

[Five diagrams](architecture.md) describe the lifecycle, registry, deployments, canary and production architecture.

1. Load all three revisions and explicitly render 1.1 with fictional inputs.
2. Reject missing variables and an attempt to replace the model behind 1.1.
3. Pin development to 1.2, production to 1.0 and staging to 1.1.
4. Resolve production and staging once as stable and candidate. Replay 1,000 synthetic sessions at four percentages without changing the aliases.
5. Promote 1.1 explicitly to production. Restore 1.0 by appending a rollback event. Development and staging remain unchanged.

### Canary routing

Hash the UTF-8 session identifier with SHA-256. Interpret the first four bytes as an unsigned big-endian integer. Select the candidate when that integer divided by 2³² is below the configured percentage divided by 100. Holding the identifier and configuration fixed keeps the assignment stable across processes. Increasing the threshold preserves existing candidate assignments. A session key keeps related requests together. A request key can split a conversation.

The observed share approximates the configured share over a sufficiently large, varied population. It is neither a quota nor a statistically validated experiment.

## Implementation

From the repository root, reuse the existing environment or run setup with Python 3.12.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m concepts.05_prompt_versioning.demo
python -m pytest -q
```

To regenerate the [recorded output](sample_output.json), run

```sh
python -m concepts.05_prompt_versioning.demo > concepts/05_prompt_versioning/sample_output.json
```

The demo uses shared settings pinned to mock mode with the revision's model and no credentials. Deployment dates are fixed UTC simulation times. The output reports character counts, rejection reasons, version hashes, cohort totals, five alias changes and two example span attribute sets. At 10%, 93 sessions received 1.1. The final production revision is 1.0. These counts describe routing only. Quality comparisons are deferred to later phases.

### Prompt observability

Each example span records `gen_ai.prompt.name`, `gen_ai.request.model` and `deployment.environment.name`. Custom `app.prompt.version`, `app.prompt.sha256`, `app.prompt.variant` and `app.execution.mode` capture the resolution decision. No input text, rendered messages, credentials or routing identifiers are exported.

Join request traces with Phase 2 usage, Phase 3 costs and Phase 4 timings using trace or attempt identity in controlled records. Group by the revision actually used, since a canary can differ from the stable alias. Future quality results can reference the same artifact digest. Keep full hashes and unique identifiers out of metric labels. Use bounded dimensions such as environment and variant for dashboards.

## Production considerations

Review template and model changes together. Verify caller compatibility, access controls and rollback targets before deployment. Pin a resolved revision for the lifetime of a request. Restrict deployment permissions independently of authoring permissions.

## Trade-offs and known limitations

Git supports review and reproducible file history. A centralized registry supports independent releases across many services but adds availability, cache consistency and authorization concerns. Here files are local and writable outside the registry. Immutability checks apply to loaded artifacts within a process. Restarting loses aliases and audit events. There is no cross-process synchronization, inference, live traffic routing or automated evaluation gate.

## Interview questions

[Ten interview questions](interview_questions.md) cover design decisions and production incidents.

## Key takeaways

Version the entire generation contract. Move aliases explicitly, record the resolved artifact and preserve rollback history. Test rendering and routing separately from model behavior.
