# LLMOps observability

[![Python tests](https://github.com/badalb/llmops-observability/actions/workflows/ci.yml/badge.svg)](https://github.com/badalb/llmops-observability/actions/workflows/ci.yml)

Ten runnable Python exercises for software engineers and architects building observable GenAI systems. Start with a single retrieval-augmented generation (RAG) trace and follow the same engineering questions through resource accounting, evaluation, agent execution and production incident investigation.

All ten concepts are implemented. The examples use fictional workloads and run offline by default. The badge links to the GitHub workflow and reflects remote runs when available. Local validation is independent of that status.

## Objectives

- Trace a request across model, retrieval, tool and delegated-agent operations.
- Attribute tokens, cost and latency to the work that incurred them.
- Version prompts and compare candidate behavior on controlled examples.
- Separate execution reliability from answer quality and evaluation coverage.
- Define service objectives, interpret error budgets and investigate tenant-specific anomalies.

## Enterprise architecture

```mermaid
flowchart LR
    G[Authenticated requests] --> A[RAG and agent runtime]
    P[Versioned prompts] --> A
    A --> T[Traces, metrics and structured logs]
    A --> U[Usage events and latency observations]
    A --> Q[Selected evaluation references]
    U --> C[Cost and resource accounting]
    B[Golden benchmark] --> E[Continuous evaluation]
    Q --> E
    E --> R[Reviewed baseline and quality gate]
    T --> M[Production monitoring]
    C --> M
    E --> M
    M --> I[Investigation and human review]
    R --> I
```

The diagram shows how the concepts fit together. Each exercise has a local entry point. The [architecture guide](docs/architecture.md) maps the code to these responsibilities. The [enterprise monitoring blueprint](docs/enterprise_monitoring_blueprint.md) describes a possible distributed deployment.

## Completed learning roadmap

| Phase | Exercise | Engineering question |
| --- | --- | --- |
| 01 | [LLM tracing](concepts/01_llm_tracing/README.md) | Which stage failed and where should the exception be recorded? |
| 02 | [Token monitoring](concepts/02_token_monitoring/README.md) | How do retries, cached tokens and unknown usage affect totals? |
| 03 | [Cost monitoring](concepts/03_cost_monitoring/README.md) | Which historical price applies to each execution? |
| 04 | [Latency monitoring](concepts/04_latency_monitoring/README.md) | What distinguishes first content, token timing and tail latency? |
| 05 | [Prompt versioning](concepts/05_prompt_versioning/README.md) | Which immutable revision did a particular request use? |
| 06 | [Model benchmarking](concepts/06_model_benchmarking/README.md) | Which candidates meet quality, cost and latency constraints? |
| 07 | [Continuous evaluation](concepts/07_continuous_evaluation/README.md) | Can two runs be compared when coverage or methods differ? |
| 08 | [Quality regression](concepts/08_quality_regression/README.md) | Which critical changes should prevent eligibility? |
| 09 | [Agent observability](concepts/09_agent_observability/README.md) | Did the agent reach its goal within policy and budget? |
| 10 | [Production monitoring](concepts/10_production_monitoring/README.md) | Which users are affected, how fast is the budget burning and what changed? |

Each directory includes implementation code, a recorded sample, architecture diagrams and interview questions. For a guided review, use the [learning summary](docs/learning_summary.md) and [interview guide](docs/interview_guide.md).

## Technology and repository layout

Python 3.12, OpenTelemetry API and SDK, OpenAI Python SDK, python-dotenv and pytest. The implementation uses standard-library Decimal arithmetic, JSON files, deterministic fixtures and in-memory telemetry.

```text
common/                    Shared configuration and tracing provider
concepts/                  Ten numbered exercises, demos and sample reports
docs/                      Consolidated architecture, operations and study guides
tests/                     Offline pytest suite
.github/workflows/ci.yml   GitHub Actions test workflow
.env.example               Optional configuration template
requirements.txt           Runtime and test dependencies
pyproject.toml             Python version, package and pytest configuration
```

## Setup

Run from the repository root on macOS or Linux. Installation needs package access. The default demonstrations and tests need no credentials or external services.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run the demonstrations

```sh
python -m concepts.01_llm_tracing.demo --scenario success
python -m concepts.01_llm_tracing.demo --scenario failure
python -m concepts.02_token_monitoring.demo
python -m concepts.03_cost_monitoring.demo
python -m concepts.04_latency_monitoring.demo
python -m concepts.05_prompt_versioning.demo
python -m concepts.06_model_benchmarking.demo
python -m concepts.07_continuous_evaluation.demo
python -m concepts.08_quality_regression.demo
python -m concepts.09_agent_observability.demo
python -m concepts.10_production_monitoring.demo
```

Add `--json` to phases 3, 4 and 6–10 for detailed reports. Phases 7 and 8 create local snapshots under ignored `.evaluation_runs/` and accept `--store PATH`. Phase 8 simulates explicit baseline approvals. Use a dedicated directory for its demo. Phase 10 uses temporary storage for its offline reference.

### Mock and optional live mode

Only the [Phase 6 benchmark](concepts/06_model_benchmarking/README.md) supports live OpenAI calls. It requires the live flag, live environment setting, a valid API key, explicit model names and positive example and call limits. SDK retries are disabled. Live calls may incur charges and real provider pricing is absent from the mock catalog.

If needed, copy `.env.example` to a private `.env` without overwriting an existing file. Environment variables override local configuration. Keep credentials, real model responses and customer inputs out of Git and telemetry.

## Tests and CI

```sh
python -m pytest -q
python -m pytest tests/test_production_monitoring.py -q
python -m concepts.08_quality_regression.cli --help
```

The [GitHub Actions workflow](.github/workflows/ci.yml) installs dependencies on Python 3.12 and runs the complete offline suite on pushes and pull requests. It requires no API keys. The [optional Phase 8 gate](concepts/08_quality_regression/README.md) checks stored artifacts and exits 0 for PASS, 1 for FAIL and 2 for INCONCLUSIVE or invalid input. The workflow tests the implementation. It does not use synthetic model scores to approve releases or trigger deployments.

## Representative recorded results

| Recorded exercise | Observation |
| --- | --- |
| [Token monitoring](concepts/02_token_monitoring/sample_output.json) | Five known calls totaled 630 tokens. One interrupted call remained unknown. |
| [Benchmark](concepts/06_model_benchmarking/sample_output.json) | Three fictional models ran 54 attempts on 18 shared examples. |
| [Quality gate](concepts/08_quality_regression/sample_output.json) | Two paired changes held aggregate success at 16/18 while structured success fell from 3/3 to 2/3. |
| [Agent replay](concepts/09_agent_observability/sample_output.json) | Five of 17 scripted tasks reached the goal. Four also passed trajectory checks. |
| [Monitoring dashboard](concepts/10_production_monitoring/sample_output.json) | One window showed 100% completion but 74% sampled task success. Another showed 92% global success and 60% for one tenant. |

These observations illustrate the behavior of controlled fixtures. They provide no estimate of real model quality, production reliability or vendor pricing.

## Production considerations and limitations

Review [production considerations](docs/production_considerations.md) before adapting any exercise. Local stores assume limited concurrency. In-process budgets can overshoot. Small holdouts, synthetic latency and authored outcomes limit inference. Real environments require durable accounting, tenant isolation, reviewed alert policies, secure retention and tested operational procedures.

Future extensions could add a collector sandbox, distributed traces across service boundaries, confidence intervals on representative holdouts, contract-aware pricing reconciliation and authenticated review workflows. No distributed backend or autonomous deployment is included.
