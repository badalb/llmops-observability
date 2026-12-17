import json
import socket
from dataclasses import replace
from decimal import Decimal
from importlib import import_module

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider

base = "concepts.06_model_benchmarking."
runner = import_module(base + "benchmark_runner")
adapter = import_module(base + "model_adapter")
evaluator = import_module(base + "evaluator")
selector = import_module(base + "model_selector")
demo = import_module(base + "demo")


@pytest.fixture
def data():
    return evaluator.load_dataset()


@pytest.fixture
def benchmark(data, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("Network access attempted")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(adapter.LiveAdapter, "__init__", offline)
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "test")
    try:
        report = runner.run(data, adapter.MockAdapter(), provider.get_tracer("test"))
        yield report, exporter.get_finished_spans()
    finally:
        provider.shutdown()


def test_dataset(data, tmp_path):
    assert len(data["examples"]) == 18
    assert {c["category"] for c in data["examples"]} == set(evaluator.RULES)
    data["examples"].append(data["examples"][0])
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        evaluator.load_dataset(path)


@pytest.mark.parametrize("index,bad", [
    (0, {"label": "Network"}), (1, {"service": "Juniper"}),
    (2, {"conclusion": "disk_full", "evidence": ["E2"]}),
    (3, {"service": "Maple", "replicas": "4"}), (4, {"evidence": ["E2"]}),
    (5, {"abstain": False}), (9, {"enabled": 0, "timeout_ms": 750}),
])
def test_rules(data, index, bad):
    case = data["examples"][index]
    assert evaluator.evaluate(case, json.dumps(case["expected"]))["passed"]
    assert not evaluator.evaluate(case, json.dumps(bad))["passed"]
    assert not evaluator.evaluate(case, "invalid")["passed"]


def test_deterministic():
    args = ("mock-small", "t01", ("", ""), runner.Config().generation)
    assert adapter.MockAdapter().execute(*args) == adapter.MockAdapter().execute(*args)


def test_accounting(benchmark):
    report, _ = benchmark
    small = report["models"]["mock-small"]
    assert (small["expected"], small["completed"], small["failed"], small["missing"]) == (18, 16, 1, 1)
    assert small["success_rate"] == small["average_score"] == 12 / 18
    assert small["completion_rate"] == 16 / 18
    assert (small["input_tokens"], small["output_tokens"]) == (1971, 230)
    assert small["known_cost_usd"] == Decimal("0.005322")
    assert small["cost_per_success_usd"] == Decimal("0.005322") / 12
    assert small["average_cost_usd"] == Decimal("0.005322") / 18
    assert [small[k] for k in ("p50_ms", "p95_ms", "p99_ms")] == [116, 152, 152]
    assert report["by_category"]["mock-medium"]["reasoning"]["success_rate"] == 2 / 3
    for row in report["attempts"]:
        if row["status"] != "success":
            assert row["cost"].total_cost > 0 and row["evaluation"]["score"] == 0


def test_zero_success_and_empty(benchmark):
    report, _ = benchmark
    failed = [r for r in report["attempts"] if r["status"] == "failed"]
    assert runner.summarize(failed)["cost_per_success_usd"] is None
    assert runner.summarize([])["success_rate"] is None
    assert runner.summarize([])["known_cost_usd"] is None


@pytest.mark.parametrize("unknown", [True, False])
def test_incomplete_cost(benchmark, unknown):
    row = benchmark[0]["attempts"][0]
    event = row["cost"].event
    if unknown:
        event = replace(event, usage=adapter.tokens.TokenUsage("unknown"))
    cost = runner.costs.calculate(event, "openai", runner.pricing.load_registry())
    summary = runner.summarize([row, dict(row, cost=cost)])
    assert summary["unknown_usage" if unknown else "unpriced"] == 1
    assert summary["known_cost_usd"] == row["cost"].total_cost
    assert summary["average_cost_usd"] is summary["cost_per_success_usd"] is None
    assert not summary["cost_complete"]


def test_selection(benchmark):
    report, _ = benchmark
    assert report["selected"] == "mock-medium"
    assert report["strict_p95_1ms_selection"] is None
    assert report["pareto"] == sorted(adapter.MODELS)
    row = report["models"]["mock-medium"]
    candidates = {"z": row, "a": row, "b": dict(row, p95_ms=260)}
    assert selector.select(candidates) == "a"
    assert selector.frontier(candidates) == ["a", "z"]


@pytest.mark.parametrize("key", ["average_cost_usd", "completion_rate", "success_rate", "p95_ms", "cost_complete"])
def test_missing_metric(benchmark, key):
    row = benchmark[0]["models"]["mock-medium"].copy()
    row.pop(key)
    assert selector.select({"only": row}) is None


def test_spans(benchmark):
    report, spans = benchmark
    assert len(spans) == 54
    for row, span in zip(report["attempts"], spans):
        attrs = span.attributes
        assert attrs["app.benchmark.run_id"] == report["run_id"]
        assert attrs["app.dataset.version"] == "v1"
        assert attrs["gen_ai.request.model"] == row["model"]
        assert attrs["app.prompt.version"] == "1.0"
        assert attrs["app.task.category"] == row["evaluation"]["category"]
        assert attrs["app.evaluation.passed"] == row["evaluation"]["passed"]
        assert attrs["gen_ai.usage.input_tokens"] == row["cost"].event.usage.input_tokens
        assert attrs["app.latency.ms"] == row["timing"].duration_ms
        assert Decimal(attrs["app.cost.usd"]) == row["cost"].total_cost
        assert "Juniper" not in span.to_json()


def test_call_cap(data):
    provider = create_provider(InMemorySpanExporter(), "test")
    try:
        config = runner.Config(max_examples=4, max_calls=8)
        result = runner.run(data, adapter.MockAdapter(), provider.get_tracer("test"), config)
        assert len(result["attempts"]) == 6
        assert all(r["expected"] == 2 for r in result["models"].values())
    finally:
        provider.shutdown()


def test_default_cli_stays_offline(monkeypatch, capsys):
    monkeypatch.setenv("LLM_EXECUTION_MODE", "live")
    monkeypatch.setattr("sys.argv", ["demo"])
    monkeypatch.setattr(demo, "load_settings", lambda: pytest.fail("live settings accessed"))
    demo.main()
    assert "Fictional" in capsys.readouterr().out
