"""Replay Phase 6 with immutable mock configurations and explicit coverage."""

import json
import re
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from importlib import import_module
from typing import Literal
from uuid import uuid4

from opentelemetry.trace import StatusCode

base = "concepts.06_model_benchmarking."
runner = import_module(base + "benchmark_runner")
adapters = import_module(base + "model_adapter")
evaluator = import_module(base + "evaluator")
Generation = runner.prompts.Generation
Trigger = Literal["manual", "scheduled", "deployment", "prompt_change", "knowledge_base_update"]
SYSTEM = "Return only a JSON object matching the requested fields."


def dataset(version):
    data = evaluator.load_dataset()
    if version == "v2":
        # A deliberately different workload mix, with no new reference labels.
        data = {"version": "v2", "examples": [c for c in data["examples"]
                                              if c["category"] != "classification"]}
    elif version != data["version"]:
        raise ValueError("Unknown dataset")
    return data


@dataclass(frozen=True, slots=True)
class Config:
    config_id: str
    dataset_version: str
    dataset_sha256: str
    trigger: Trigger = "manual"
    evaluator_version: str = "rules-v1"
    prompt_version: str = "1.0"
    model: str = "mock-medium"
    application_version: str = "baseline"
    generation: Generation = Generation(0, 128)
    retrieval_id: str | None = None
    execution_mode: Literal["mock"] = "mock"
    max_examples: int | None = None

    def __post_init__(self):
        if (not self.config_id.strip() or self.execution_mode != "mock"
                or self.model not in adapters.MODELS or self.prompt_version not in ("1.0", "1.1")
                or self.application_version not in ("baseline", "degraded", "outage")
                or self.evaluator_version != "rules-v1" or self.dataset_version not in ("v1", "v2")
                or not re.fullmatch("[0-9a-f]{64}", self.dataset_sha256)
                or not isinstance(self.generation, Generation)
                or self.retrieval_id is not None and not isinstance(self.retrieval_id, str)
                or self.trigger not in ("manual", "scheduled", "deployment", "prompt_change",
                                        "knowledge_base_update")):
            raise ValueError("Invalid mock evaluation configuration")
        if self.max_examples is not None and (type(self.max_examples) is not int or self.max_examples < 1):
            raise ValueError("Expected a positive example limit")


class FixtureAdapter(adapters.MockAdapter):
    def __init__(self, config):
        self.config = config

    def execute(self, model, example_id, messages, generation):
        outcome = super().execute(model, example_id, messages, generation)
        if self.config.prompt_version == "1.1" and example_id == "t15":
            outcome = replace(outcome, response=json.dumps(adapters.FIXTURES["t15"]))
        if self.config.application_version == "degraded":
            outcome = replace(outcome, duration_ms=outcome.duration_ms + 40)
            if example_id in ("t04", "t10"):
                outcome = replace(outcome, response='{"unexpected":true}')
        if self.config.application_version == "outage" and example_id in ("t01", "t02"):
            outcome = adapters.Outcome(None, adapters.tokens.TokenUsage("unknown"), 500, "failed")
        return outcome


def diagnostic(cases, rows, kind):
    categories = {"schema": {"structured"}, "evidence": {"reasoning", "evidence"},
                  "abstention": {"abstention"}}[kind]
    applicable = {case["id"]: case for case in cases if case["category"] in categories}
    checks = []
    for row in rows:
        if row["example_id"] not in applicable or row["status"] != "success":
            continue
        expected = applicable[row["example_id"]]["expected"]
        if row["evaluation"]["reason"] == "invalid JSON":
            checks.append(False)
            continue
        actual = json.loads(row["response"])
        if kind == "schema":
            checks.append(isinstance(actual, dict) and actual.keys() == expected.keys()
                          and all(type(actual[k]) is type(v) for k, v in expected.items()))
        elif kind == "evidence":
            checks.append(isinstance(actual, dict) and evaluator.matches(
                "exact_evidence", {"evidence": actual.get("evidence")}, {"evidence": expected["evidence"]}))
        else:
            checks.append(row["evaluation"]["passed"])
    return {"applicable": len(applicable), "evaluated": len(checks),
            "rate": sum(checks) / len(checks) if checks else None}


def summarize(cases, rows):
    base_metrics = runner.summarize(rows)
    expected, attempted = len(cases), len(rows)
    evaluated = base_metrics["completed"]
    passed = base_metrics["successful_tasks"]
    unattempted = expected - attempted
    inputs, outputs = base_metrics["input_tokens"], base_metrics["output_tokens"]
    return {
        "expected": expected, "attempted": attempted, "evaluated": evaluated,
        "successful_tasks": passed, "failed_quality": evaluated - passed,
        "execution_failures": base_metrics["failed"], "missing_responses": base_metrics["missing"],
        "unattempted": unattempted, "missing_evaluations": base_metrics["missing"] + unattempted,
        "task_success_rate": passed / expected if expected else None,
        "coverage": evaluated / expected if expected else None,
        "quality_pass_rate": passed / evaluated if evaluated else None,
        "completion_rate": base_metrics["completion_rate"],
        "average_score": base_metrics["average_score"],
        "total_tokens": inputs + outputs if inputs is not None else None,
        "known_cost_usd": str(base_metrics["known_cost_usd"]) if base_metrics["known_cost_usd"] is not None else None,
        "cost_complete": base_metrics["cost_complete"] and not unattempted,
        **{k: base_metrics[k] for k in ("unknown_usage", "unpriced", "average_ms", "p50_ms", "p95_ms", "p99_ms")},
        **{key: diagnostic(cases, rows, key) for key in ("schema", "evidence", "abstention")},
    }


def execute(config: Config, store, tracer, *, stop_after=None, clock=lambda: datetime.now(UTC),
            fixture_class=FixtureAdapter):
    if not issubclass(fixture_class, FixtureAdapter):
        raise ValueError("Expected a mock evaluation fixture")
    data = dataset(config.dataset_version)
    if config.dataset_sha256 != runner.fingerprint(data):
        raise ValueError("Dataset fingerprint mismatch")
    cases = data["examples"][:config.max_examples]
    if stop_after is not None and (type(stop_after) is not int or stop_after < 0):
        raise ValueError("Invalid interruption point")
    count = len(cases[:stop_after])
    started = clock()
    run_id = str(uuid4())
    with tracer.start_as_current_span("evaluation.run") as root:
        root.set_attributes({
            "app.evaluation.run_id": run_id, "app.evaluation.trigger": config.trigger,
            "app.dataset.version": config.dataset_version, "app.evaluator.version": config.evaluator_version,
            "gen_ai.request.model": config.model, "app.prompt.version": config.prompt_version,
            "app.evaluation.expected": len(cases),
        })
        with tracer.start_as_current_span("evaluation.execute"):
            rows = []
            if count:
                plan = runner.Config((config.model,), count, count, generation=config.generation)
                system = SYSTEM + (" Include all supporting evidence IDs." if config.prompt_version == "1.1" else "")
                report = runner.run(data, fixture_class(config), tracer, plan,
                                    prompt_version=config.prompt_version, system_template=system)
                rows = report["attempts"]
        with tracer.start_as_current_span("evaluation.aggregate"):
            metrics = summarize(cases, rows)
            status = "completed" if len(rows) == len(cases) else "partial" if rows else "failed"
            categories = {}
            for category in sorted({c["category"] for c in cases}):
                group = [c for c in cases if c["category"] == category]
                subset = [r for r in rows if r["evaluation"]["category"] == category]
                categories[category] = summarize(group, subset)
            examples = []
            for case, row in zip(cases, rows):
                cost = row["cost"]
                examples.append(dict(example_id=case["id"], status=row["status"],
                                     evaluation=row["evaluation"], prompt_hash=row["prompt_hash"],
                                     usage=asdict(cost.event.usage), pricing_version=cost.pricing_version,
                                     cost_usd=str(cost.total_cost) if cost.total_cost is not None else None,
                                     latency_ms=row["timing"].duration_ms))
            examples.extend(dict(example_id=c["id"], status="unattempted", evaluation=None)
                            for c in cases[len(rows):])
            run = dict(run_id=run_id, started_at=started.isoformat(), completed_at=clock().isoformat(),
                       methodology={"scoring": "binary-v1", "metrics": "phase7-v1",
                                    "latency_source": "synthetic", "latency_unit": "ms",
                                    "currency": "USD", "rate_unit": "fraction"},
                       config=asdict(config), example_ids=[c["id"] for c in cases], status=status,
                       metrics=metrics, categories=categories, examples=examples)
        with tracer.start_as_current_span("evaluation.persist"):
            store.save(run)
        root.set_attributes({"app.evaluation.coverage": metrics["coverage"],
                             "app.evaluation.task_success_rate": metrics["task_success_rate"],
                             "app.evaluation.status": status})
        if status != "completed":
            root.set_status(StatusCode.ERROR)
        return run
