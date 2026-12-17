# LLMOps observability

A Python engineering reference for experienced software engineers and architects working on LLMOps. Phases 0–9 are complete. The exercises progress from shared configuration and request tracing through token, cost and latency monitoring, prompt lifecycle management, model benchmarking, continuous evaluation, quality regression detection and agent observability.

All nine exercises run offline by default. Phase 6 alone offers optional live calls. Phase 7 reuses its mock benchmark to track quality, coverage and operational metrics over time. Phase 8 compares stored evaluations against explicitly approved baselines and emits CI exit codes. Phase 9 traces scripted agents, tool permissions, budgets and delegation. Phase 10 remains an outline.

## Learning objectives

Learn to diagnose individual requests, relate latency and usage to cost, and evaluate the quality impact of model and prompt changes. Use those signals to design production monitoring.

## Technology stack

Python 3.12, OpenTelemetry API and SDK for telemetry, OpenAI Python SDK for optional live benchmarks, python-dotenv for local configuration and pytest for testing.

## Project structure

- `concepts/` contains nine runnable exercises and one outline.
- `common/config.py` reads shared settings. `common/telemetry.py` creates isolated tracing providers.
- `tests/` contains offline configuration, tracing, token, cost, latency, prompt lifecycle, benchmarking, continuous evaluation, regression gate and agent tests.
- `docs/` contains the [interview guide](docs/interview_guide.md), [learning summary](docs/learning_summary.md) and future architecture and production notes.
- `requirements.txt` lists dependencies. `pyproject.toml` defines project metadata and pytest settings.

## Learning roadmap

1. [LLM tracing](concepts/01_llm_tracing/README.md) — **Completed** — Follow a simulated RAG request across nested spans.
2. [Token monitoring](concepts/02_token_monitoring/README.md) — **Completed** — Aggregate simulated usage across requests, models and tenants.
3. [Cost monitoring](concepts/03_cost_monitoring/README.md) — **Completed** — Price usage by execution date and monitor tenant budgets.
4. [Latency monitoring](concepts/04_latency_monitoring/README.md) — **Completed** — Measure request latency, streaming progress, tail percentiles and budget overruns.
5. [Prompt versioning](concepts/05_prompt_versioning/README.md) — **Completed** — Register immutable revisions, route a canary and roll back production.
6. [Model benchmarking](concepts/06_model_benchmarking/README.md) — **Completed** — Compare three fictional models on a common golden dataset.
7. [Continuous evaluation](concepts/07_continuous_evaluation/README.md) — **Completed** — Replay versioned evaluations and analyze coverage, quality and cost history.
8. [Quality regression](concepts/08_quality_regression/README.md) — **Completed** — Compare paired outcomes and apply configurable quality and operational gates.
9. [Agent observability](concepts/09_agent_observability/README.md) — **Completed** — Trace agent trajectories, tool attempts, resource limits and delegated tasks.
10. [Production monitoring](concepts/10_production_monitoring/README.md) — Choose service indicators and actionable alerts.

## Installation

From the repository root on macOS or Linux, run

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run Phase 1

Both scenarios always run in mock mode, regardless of environment settings.

```sh
python -m concepts.01_llm_tracing.demo --scenario success
python -m concepts.01_llm_tracing.demo --scenario failure
```

## Run Phase 2

The [token monitoring demo](concepts/02_token_monitoring/README.md) uses simulated provider reports, an estimated response and an interrupted stream. It always runs offline.

```sh
python -m concepts.02_token_monitoring.demo
```

## Run Phase 3

The [cost monitoring demo](concepts/03_cost_monitoring/README.md) uses fictional rates and simulated usage. Add `--json` for the complete ledger and grouped reports.

```sh
python -m concepts.03_cost_monitoring.demo
```

## Run Phase 4

The [latency demo](concepts/04_latency_monitoring/README.md) separates a measured local mock request from deterministic synthetic workloads. Add `--json` for the full trace and histogram report.

```sh
python -m concepts.04_latency_monitoring.demo
```

## Run Phase 5

The [prompt lifecycle demo](concepts/05_prompt_versioning/README.md) renders fictional incident inputs locally and reports deployment history, canary allocations and safe span metadata.

```sh
python -m concepts.05_prompt_versioning.demo
```

## Run Phase 6

The [model benchmark](concepts/06_model_benchmarking/README.md) defaults to offline fixtures. Add `--json` for the full per-attempt report. Optional live execution requires explicit model IDs, example and call limits, live settings and the live flag.

```sh
python -m concepts.06_model_benchmarking.demo
```

## Run Phase 7

The [continuous evaluation replay](concepts/07_continuous_evaluation/README.md) creates eight immutable run files in `.evaluation_runs/`. Use `--store PATH` for another location or `--json` for a structured report.

```sh
python -m concepts.07_continuous_evaluation.demo
```

## Run Phase 8

The [regression demo](concepts/08_quality_regression/README.md) uses an isolated mock history in `.evaluation_runs/phase8/`. The separate CLI reads stored runs and returns 0 for PASS, 1 for FAIL or 2 for INCONCLUSIVE and invalid inputs.

```sh
python -m concepts.08_quality_regression.demo
python -m concepts.08_quality_regression.cli --help
```

## Run Phase 9

The [agent observability demo](concepts/09_agent_observability/README.md) replays 17 offline scenarios. Add `--json` for nested agent executions, tool records, trajectory scores and telemetry counts.

```sh
python -m concepts.09_agent_observability.demo
```

## Tests

```sh
python -m pytest -q
```

After installation the tests run offline without credentials or external services. They use isolated configuration files.

## Mock and live execution

Call `common.config.load_settings()` to read settings. Environment variables override the root `.env` file. With no configuration, `LLM_EXECUTION_MODE=mock` ignores credentials and `OPENAI_MODEL` defaults to `gpt-4o-mini`.

To customize settings, copy `.env.example` to `.env` if you have no local file. Setting `LLM_EXECUTION_MODE=live` requires a nonempty `OPENAI_API_KEY`. Phase 0 only validates configuration. Optional live benchmarks may incur charges. Keep secrets out of version control and never log credentials or serialize settings into telemetry.
