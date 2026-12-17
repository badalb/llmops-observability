"""One attempt per model and case, including unsuccessful executions."""

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from importlib import import_module
from uuid import uuid4

from opentelemetry.trace import StatusCode, format_trace_id

from .evaluator import evaluate
from .model_adapter import Adapter, MODELS, tokens
from .model_selector import Constraints, frontier, select

costs = import_module("concepts.03_cost_monitoring.cost_monitoring")
pricing = import_module("concepts.03_cost_monitoring.pricing")
latency = import_module("concepts.04_latency_monitoring.latency_monitoring")
prompts = import_module("concepts.05_prompt_versioning.prompt_registry")
render = import_module("concepts.05_prompt_versioning.prompt_renderer").render
EPOCH = datetime(2025, 3, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Config:
    models: tuple[str, ...] = MODELS
    max_examples: int = 18
    max_calls: int = 54
    mode: str = "mock"
    generation: prompts.Generation = prompts.Generation(0, 128)

    def __post_init__(self):
        object.__setattr__(self, "models", tuple(self.models))
        if not self.models or len(set(self.models)) != len(self.models) or any(
            not name.strip() for name in self.models
        ):
            raise ValueError("Provide distinct non-empty models")
        if self.mode not in ("mock", "live") or self.max_examples < 1 or self.max_calls < len(self.models):
            raise ValueError("Require positive limits and one full model round")


def summarize(rows):
    n = len(rows)
    failed = sum(r["status"] == "failed" for r in rows)
    missing = sum(r["status"] == "missing" for r in rows)
    passed = sum(r["evaluation"]["passed"] for r in rows)
    usage = tokens.summarize([r["cost"].event for r in rows])
    money = costs.summarize([r["cost"] for r in rows])
    known = money["amounts"].get("USD", {}).get("known_total")
    complete = bool(n) and all(r["cost"].currency == "USD" and r["cost"].total_cost is not None
                               for r in rows)
    times = latency.summarize([r["timing"] for r in rows])
    return {
        "expected": n, "completed": n - failed - missing, "failed": failed, "missing": missing,
        "successful_tasks": passed, "completion_rate": (n - failed - missing) / n if n else None,
        "success_rate": passed / n if n else None,
        "average_score": sum(r["evaluation"]["score"] for r in rows) / n if n else None,
        "input_tokens": usage["input_tokens"], "output_tokens": usage["output_tokens"],
        "unknown_usage": money["unknown"], "unpriced": money["unpriced"],
        "known_cost_usd": known, "cost_complete": complete,
        "average_cost_usd": known / n if complete else None,
        "cost_per_success_usd": known / passed if complete and passed else None,
        **{k: times[k] for k in ("average_ms", "p50_ms", "p95_ms", "p99_ms")},
    }


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def run(data, adapter: Adapter, tracer, config=Config(), limits=Constraints(), *,
        prompt_version="1.0", system_template="Return only a JSON object matching the requested fields."):
    cases = data["examples"][:min(config.max_examples, config.max_calls // len(config.models))]
    run_id = str(uuid4())
    mock = config.mode == "mock"
    registry = pricing.load_registry()
    rows = []
    for model in config.models:
        prompt = prompts.Prompt("support_benchmark", prompt_version, "Support JSON contract",
                                system_template,
                                "{task}", ("task",), model, config.generation, EPOCH)
        for case in cases:
            messages = render(prompt, {"task": case["input"]})
            attempt = f"{run_id}/{model}/{case['id']}/1"
            with tracer.start_as_current_span("benchmark.attempt", record_exception=False,
                                              set_status_on_exception=False) as span:
                start = EPOCH if mock else datetime.now(UTC)
                result = adapter.execute(model, case["id"], messages, config.generation)
                evaluation = evaluate(case, result.response, result.status)
                status = "missing" if evaluation["reason"] == "missing response" else result.status
                trace = format_trace_id(span.get_span_context().trace_id)
                event = tokens.UsageEvent(case["id"], "benchmark", model, case["category"],
                                          attempt, result.usage, config.mode, trace, attempt, start)
                cost = costs.calculate(event, "mock" if mock else "openai", registry)
                timing = latency.LatencyRecord(case["id"], "benchmark", attempt, start,
                                               result.duration_ms, result.status, model, trace,
                                               "synthetic" if mock else "live")
                attrs = {
                    "app.benchmark.run_id": run_id, "app.dataset.version": data["version"],
                    "gen_ai.request.model": model, "gen_ai.prompt.name": prompt.name,
                    "app.prompt.version": prompt.version, "app.task.category": case["category"],
                    "app.evaluation.passed": evaluation["passed"], "app.execution.status": status,
                    "app.cost.status": cost.status, "app.latency.ms": timing.duration_ms,
                    "app.latency.source": "synthetic" if mock else "measured",
                }
                if cost.total_cost is not None:
                    attrs["app.cost.usd"] = str(cost.total_cost)
                if result.usage.total_tokens is not None:
                    attrs["gen_ai.usage.input_tokens"] = result.usage.input_tokens
                    attrs["gen_ai.usage.output_tokens"] = result.usage.output_tokens
                span.set_attributes(attrs)
                if status != "success":
                    span.set_status(StatusCode.ERROR)
                rows.append(dict(example_id=case["id"], model=model, prompt_version=prompt.version,
                                 prompt_hash=prompt.content_hash, attempt=1, response=result.response,
                                 status=status, evaluation=evaluation, cost=cost, timing=timing))

    models, categories = {}, {}
    for model in config.models:
        subset = [row for row in rows if row["model"] == model]
        models[model] = summarize(subset)
        categories[model] = {
            category: summarize([r for r in subset if r["evaluation"]["category"] == category])
            for category in sorted({case["category"] for case in cases})
        }
    return {
        "notice": ("Fictional models, synthetic latency and usage, illustrative USD rates."
                   if mock else "Live measured latency. OpenAI pricing unavailable."),
        "run_id": run_id, "dataset_version": data["version"],
        "dataset_sha256": fingerprint(data),
        "config": asdict(config), "models": models, "by_category": categories,
        "constraints": asdict(limits), "selected": select(models, limits),
        "strict_p95_1ms_selection": select(models, replace(limits, max_p95_ms=1)),
        "pareto": frontier(models), "attempts": rows,
    }
