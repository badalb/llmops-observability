import socket
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from importlib import import_module

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider

base = "concepts.07_continuous_evaluation."
demo = import_module(base + "demo")
orchestrator = import_module(base + "evaluation_orchestrator")
baseline = next(demo.scenarios())[1]


@pytest.fixture
def local(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("Network or live execution attempted")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(orchestrator.adapters.LiveAdapter, "__init__", offline)
    monkeypatch.setenv("LLM_EXECUTION_MODE", "live")
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "test")
    store = demo.EvaluationStore(tmp_path)
    ticks = iter(datetime(2025, 3, 1, tzinfo=UTC) + timedelta(seconds=i) for i in range(100))

    def run(config=baseline, stop=None):
        return demo.execute(config, store, provider.get_tracer("test"), stop_after=stop,
                            clock=lambda: next(ticks))

    try:
        yield run, store, exporter
    finally:
        provider.shutdown()


@pytest.mark.parametrize("change", [
    {"config_id": ""}, {"execution_mode": "live"}, {"trigger": "other"},
    {"max_examples": 0}, {"max_examples": True}, {"generation": {}},
    {"dataset_sha256": "bad"}, {"model": "not-mock"}, {"prompt_version": "latest"},
])
def test_invalid_config(change):
    with pytest.raises(ValueError):
        replace(baseline, **change)


def test_immutable_and_fingerprint(local):
    run, store, _ = local
    with pytest.raises(FrozenInstanceError):
        baseline.model = "other"
    with pytest.raises(FrozenInstanceError):
        baseline.generation.temperature = 1
    with pytest.raises(ValueError, match="fingerprint"):
        run(replace(baseline, dataset_sha256="0" * 64))
    assert not store.history()


def test_repeat_and_store(local):
    run, store, _ = local
    first, second = run(), run()
    assert first["metrics"] == second["metrics"]
    assert first["run_id"] != second["run_id"]
    assert first["status"] == "completed"
    assert store.load(first["run_id"]) == first
    store.save(first)
    with pytest.raises(ValueError, match="Conflicting"):
        store.save(dict(first, status="partial"))
    assert store.load(first["run_id"]) == first
    assert demo.compare(first, second)["delta"]["task_success_rate"] == 0
    first["config"]["generation"]["temperature"] = 1
    assert store.load(first["run_id"])["config"]["generation"]["temperature"] == 0


def test_denominators_and_categories(local):
    record = local[0]()
    m = record["metrics"]
    assert m["expected"] == m["attempted"] == 18
    assert m["evaluated"] == 17 and m["failed_quality"] == m["missing_evaluations"] == 1
    assert m["quality_pass_rate"] == 16/17
    assert m["task_success_rate"] == m["average_score"] == 16/18
    assert m["coverage"] == m["completion_rate"] == 17/18
    assert m["evidence"] == {"applicable": 6, "evaluated": 5, "rate": 4/5}
    assert m["schema"]["rate"] == m["abstention"]["rate"] == 1
    assert record["categories"]["reasoning"]["successful_tasks"] == 2
    assert (m["known_cost_usd"], m["total_tokens"], m["p95_ms"]) == ("0.012732", 2495, 232)


@pytest.mark.parametrize("name,config,limit", list(demo.scenarios()))
def test_reconciliation(local, name, config, limit):
    record = local[0](config, limit)
    for m in [record["metrics"], *record["categories"].values()]:
        assert m["expected"] == sum(m[k] for k in ("successful_tasks", "failed_quality",
                                                  "execution_failures", "missing_evaluations"))
        assert m["attempted"] + m["unattempted"] == m["expected"]
        assert m["missing_evaluations"] == m["missing_responses"] + m["unattempted"]
    assert len(record["examples"]) == record["metrics"]["expected"]


def test_failure_and_partial(local):
    run, store, _ = local
    assert store.latest_completed() is None
    full = run(replace(baseline, application_version="outage"))
    m = full["metrics"]
    assert full["status"] == "completed" and m["execution_failures"] == m["unknown_usage"] == 2
    assert not m["cost_complete"] and m["quality_pass_rate"] == 14/15
    partial = run(stop=8)
    assert partial["status"] == "partial"
    assert partial["metrics"]["coverage"] == 8/18
    assert partial["metrics"]["completion_rate"] == 1
    assert partial["metrics"]["missing_evaluations"] == 10
    assert not demo.compare(full, partial)["comparable"]
    failed = run(stop=0)
    assert failed["status"] == "failed"
    assert failed["metrics"]["coverage"] == 0
    for key in ("average_ms", "total_tokens", "known_cost_usd", "quality_pass_rate", "average_score"):
        assert failed["metrics"][key] is None
    assert failed["metrics"]["schema"]["rate"] is None
    assert store.latest_completed() == full


def test_history_and_comparison(local):
    run, store, _ = local
    first = run()
    prompt = run(replace(baseline, prompt_version="1.1"))
    changed = run(list(demo.scenarios())[-1][1])
    assert store.history(model="mock-medium", prompt_version="1.1", dataset_version="v1") == [prompt]
    assert store.history(model="mock-large") == []
    assert store.history() == [first, prompt, changed]
    assert store.latest_completed(dataset_version="v1") == prompt
    history = demo.trends([changed, first, prompt])
    assert [h["metrics"]["successful_tasks"] for h in history] == [16, 17, 14]
    delta = demo.compare(first, prompt)
    assert delta["comparable"] and delta["application_changes"] == ["prompt_version"]
    assert delta["delta"]["task_success_rate"] == pytest.approx(1/18)
    assert "delta" not in demo.compare(prompt, changed)
    assert not demo.compare(first, run(replace(baseline, max_examples=4)))["comparable"]
    assert not demo.compare(None, prompt)["comparable"]
    assert not demo.compare(first, dict(first, config=dict(first["config"], evaluator_version="v2")))["comparable"]
    outage = run(replace(baseline, application_version="outage"))
    assert demo.compare(first, outage)["delta"]["known_cost_usd"] is None


@pytest.mark.parametrize("rate", [-1, 101, float("nan"), True])
def test_invalid_rates(rate):
    with pytest.raises(ValueError):
        demo.SamplingPolicy(10, {"evidence": rate})


def test_sampling():
    policy = demo.SamplingPolicy(0, {"rare": 100}, {"risk"}, 80)
    assert not policy.selected("id", "default")
    assert policy.selected("id", "rare")
    assert policy.rate("risk") == 80
    assert policy.simulate(["risk"]) == policy.simulate(["risk"])
    assert demo.SamplingPolicy(100).simulate(["all"])["selected"] == 2000


def test_spans(local):
    run, _, exporter = local
    result = run()
    spans = exporter.get_finished_spans()
    root = spans[-1]
    assert root.name == "evaluation.run"
    assert root.attributes["app.evaluation.run_id"] == result["run_id"]
    assert root.attributes["app.evaluation.coverage"] == 17/18
    assert root.attributes["app.evaluation.status"] == "completed"
    children = {s.name: s for s in spans[:-1] if s.parent.span_id == root.context.span_id}
    assert set(children) == {"evaluation.execute", "evaluation.aggregate", "evaluation.persist"}
    attempts = [s for s in spans if s.name == "benchmark.attempt"]
    assert len(attempts) == 18
    assert all(s.parent.span_id == children["evaluation.execute"].context.span_id for s in attempts)
    assert all("Juniper" not in s.to_json() for s in spans)
