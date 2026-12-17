import json
import socket
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from importlib import import_module

import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider

base = "concepts.10_production_monitoring."
demo = import_module(base + "demo")
models = import_module(base + "monitoring_models")
slo = import_module(base + "slo_evaluator")
budget = import_module(base + "error_budget")
health = import_module(base + "health_evaluator")
incident = import_module(base + "incident_correlator")
window = models.Window(demo.START, demo.START + timedelta(minutes=1))
events = demo.traffic(window, "healthy")
objectives, rules, _ = slo.load_policy()


@pytest.fixture(scope="module")
def replay():
    exporter = InMemorySpanExporter()
    reader = InMemoryMetricReader()
    provider = create_provider(exporter, "support")
    meters = MeterProvider(metric_readers=[reader], shutdown_on_exit=False)
    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("LLM_EXECUTION_MODE", "live")
            patch.setenv("OPENAI_API_KEY", "test-no-credentials")
            patch.setattr(socket.socket, "connect", lambda *_: pytest.fail("network"))
            result = demo.replay(provider.get_tracer("test"), meters.get_meter("test"))
        parsed = json.loads(json.dumps(result, default=demo.encode, allow_nan=False))
        yield {w["scenario"]: w for w in parsed["windows"]}, exporter.get_finished_spans(), reader
    finally:
        provider.shutdown()
        meters.shutdown()


@pytest.mark.parametrize("change", [
    {"event_id": ""}, {"latency_ms": -1}, {"ttft_ms": float("nan")}, {"source": "unknown"},
    {"status": "bad"}, {"timestamp": demo.START.replace(tzinfo=None)}, {"security": ("other",)},
])
def test_invalid_event(change):
    with pytest.raises(ValueError):
        replace(events[0], **change)


def test_window_deduplication():
    with pytest.raises(ValueError):
        models.Window(window.end, window.start)
    outside = replace(events[0], timestamp=window.end)
    snap = demo.aggregate([events[0], events[0], outside], window)
    assert snap.operational["attempted"] == 1
    assert snap.financial["known_tokens"] == 120
    with pytest.raises(ValueError):
        demo.aggregate([events[0], replace(events[0], status="failed")], window)


def test_operational_metrics():
    snap = demo.aggregate(demo.traffic(window, "provider_failure"), window)
    op = snap.operational
    assert op["attempted"] == op["expected"] == 100
    assert op["completed"] == op["successful"] == 90
    assert op["failure_rate"] == op["timeout_rate"] == .1
    assert op["retry_rate"] == .11
    assert op["throughput_rps"] == 100/60
    assert op["p95_ms"] == 1000 and op["ttft_ms"] == 60


def test_population_percentiles():
    snap = demo.aggregate(events, window)
    assert [snap.operational[k] for k in ("p50_ms", "p95_ms", "p99_ms")] == [199, 244, 248]
    assert demo.aggregate(events, window, tenant="beta").operational["p95_ms"] == 248
    assert demo.aggregate(events, window, workload="evidence", model="mock-small").operational["attempted"] == 26


def test_quality_and_cost():
    s = demo.aggregate(demo.traffic(window, "prompt_change"), window)
    assert s.quality["coverage"] == .5
    assert s.quality["task_success"] == 37/50
    assert s.quality["evidence"] == {"rate": 0, "samples": 13}
    assert s.financial["input_tokens"] == 10000 and s.financial["output_tokens"] == 2000
    assert s.financial["known_cost_usd"] == Decimal(".032")
    assert s.financial["average_cost_usd"] == Decimal(".00032")
    assert s.financial["cost_per_success_usd"] == Decimal(".016")/37
    assert s.financial["utilization"] == Decimal(".32")


def test_unknowns():
    first = replace(events[0], usage=None, passed=None, evaluated_at=None, ttft_ms=None)
    snap = demo.aggregate([first, *events[1:]], window)
    assert not snap.financial["cost_complete"]
    assert snap.financial["average_cost_usd"] is None
    assert snap.quality["coverage"] == .49 and snap.quality["quality_pass"] == 1
    assert snap.quality["task_success"] == .98
    assert snap.indicators["ttft_ms"].value is None
    assert budget.calculate(snap.indicators["task_success"], objectives["task_success"]).status == "UNKNOWN"
    empty = demo.aggregate([], window, expected=100)
    assert empty.operational["completion_rate"] is None and empty.security["policy_violation"] is None
    assert empty.financial["known_cost_usd"] is None


def test_nested_agents(replay):
    agents = replay[0]["healthy"]["agents"]
    assert agents["attempted_tasks"] == 2 and agents["executions"] == 3
    assert agents["known_tokens"] == 720 and agents["llm_calls"] == 6
    assert agents["retries"] == 1 and agents["tool_success_rate"] == .8
    bad = replay[0]["agent_failures"]["agents"]
    assert bad["loop_rate"] == bad["budget_exhaustion_rate"] == 1/3
    assert bad["tool_success_rate"] == .75


@pytest.mark.parametrize("row", [["max", .8, 3, "quality"], ["min", 2, 3, "quality"],
                                 ["min", .9, 0, "quality"], ["min", .9, 3, "bad"]])
def test_policy_validation(tmp_path, row):
    path = tmp_path / "bad.json"
    data = json.loads(slo.Path(slo.__file__).with_name("monitoring_policy.json").read_text())
    data["slos"]["task_success"] = row
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        slo.load_policy(path)


def test_slo_states(replay):
    rows = replay[0]
    assert all(x["status"] == "MET" for x in rows["healthy"]["slos"].values())
    assert rows["thin_sample"]["slos"]["task_success"]["status"] == "UNKNOWN"
    assert rows["stale"]["slos"]["evaluation_age_s"]["status"] == "BREACHED"
    group = demo.aggregate(events, window, workload="structured")
    assert slo.evaluate(group, objectives)["abstention"]["status"] == "NOT_APPLICABLE"
    nonstream = demo.aggregate(events[1::2], window)
    assert slo.evaluate(nonstream, objectives)["ttft_ms"]["status"] == "NOT_APPLICABLE"


@pytest.mark.parametrize("good,state,remaining,burn", [
    (100, "AVAILABLE", 2, 0), (99, "AVAILABLE", 1, .5),
    (98, "EXHAUSTED", 0, 1), (90, "EXCEEDED", -8, 5),
])
def test_budget(good, state, remaining, burn):
    b = budget.calculate(models.SLI(good/100, 100, good=good), objectives["completion_rate"])
    assert (b.status, b.remaining, b.burn_rate) == (state, remaining, burn)
    assert b.consumption_pct == (100-good)*50


def test_budget_edges():
    target = objectives["completion_rate"]
    for sli in [models.SLI(None, 0), models.SLI(1, 3, good=3), models.SLI(None, 100)]:
        assert budget.calculate(sli, target).status == "UNKNOWN"
    strict = budget.calculate(models.SLI(.99, 100, good=99), replace(target, target=1))
    assert strict.burn_rate is strict.consumption_pct is None and strict.status == "EXCEEDED"
    assert budget.calculate(models.SLI(1, 99, good=99), target).permitted == 1
    with pytest.raises(ValueError):
        budget.calculate(models.SLI(10, 100), objectives["p95_ms"])


def alert(rows, scenario, name):
    return next(a for a in rows[scenario]["alerts"] if a["name"] == name)


def test_lifecycle(replay):
    rows = replay[0]
    lifecycle = [alert(rows, name, "quality") for name in
                 ("prompt_change", "quality_sustained", "quality_repeat", "restored", "recovered")]
    assert [a["state"] for a in lifecycle] == ["PENDING", "FIRING", "FIRING", "RECOVERING", "RESOLVED"]
    assert sum(a["would_notify"] for a in lifecycle) == 1
    assert len({a["fingerprint"] for a in lifecycle}) == 1
    assert alert(rows, "transient", "latency")["state"] == "PENDING"
    assert alert(rows, "normal", "latency")["state"] == "NORMAL"
    assert alert(rows, "missing", "availability")["state"] == "FIRING"
    assert alert(rows, "missing", "missing")["would_notify"]


def test_dedup_and_cooldown():
    rule = next(r for r in rules if r.name == "security")
    engine = demo.AlertEngine([replace(rule, recovery_seconds=0, cooldown_seconds=300)])
    for i, name in enumerate(["security", "healthy", "security"]):
        t = window.start + timedelta(minutes=i)
        w = models.Window(t, t + timedelta(minutes=1))
        snapshot = demo.aggregate(demo.traffic(w, name), w)
        output = engine.update(snapshot, {}, {})
        assert output[0]["would_notify"] == (i == 0)
        assert engine.update(snapshot, {}, {}) == []


@pytest.mark.parametrize("scenario,status", [
    ("healthy", "HEALTHY"), ("missing", "UNKNOWN"), ("thin_sample", "UNKNOWN"),
    ("prompt_change", "DEGRADED"), ("agent_sustained", "DEGRADED"),
    ("security", "CRITICAL"), ("provider_failure", "CRITICAL"),
])
def test_health(replay, scenario, status):
    assert replay[0][scenario]["health"] == status


def test_security_precedence(replay):
    assert alert(replay[0], "security", "security")["would_notify"]
    snapshot = demo.aggregate([replace(events[0], security=("policy_violation",), complete=False)], window)
    assert health.classify(snapshot, slo.evaluate(snapshot, objectives))[0] == "CRITICAL"


def test_tenants_and_availability(replay):
    rows = replay[0]
    assert rows["prompt_change"]["dimensions"]["availability"] == "HEALTHY"
    skew = rows["tenant_skew"]
    assert skew["slos"]["task_success"]["status"] == "MET"
    assert skew["tenants"]["alpha"]["health"] == "HEALTHY"
    beta = skew["tenants"]["beta"]
    assert beta["quality"]["task_success"] == .6
    assert beta["slo_status"]["average_cost_usd"] == "BREACHED"


def test_investigation(replay):
    rows = replay[0]
    items = rows["prompt_change"]["investigation"]
    assert {i["change"]["kind"] for i in items} == {"prompt_version", "retrieval"}
    assert all(i["proven_cause"] is False for i in items)
    assert not rows["restored"]["investigation"]
    assert {i["change"]["kind"] for i in rows["cost_latency"]["investigation"]} == {"model", "application_version"}
    snap = demo.aggregate(demo.traffic(window, "prompt_change"), window)
    event = demo.changes_at(window, "prompt_change")[0]
    assert not incident.correlate(snap, slo.evaluate(snap, objectives), [
        replace(event, timestamp=window.end), replace(event, workload="other"), replace(event, current="other")
    ])


def test_telemetry(replay):
    rows, spans, reader = replay
    windows = [s for s in spans if s.name == "monitoring.window"]
    assert len(windows) == len(rows)
    assert "app.window.start" in windows[0].attributes
    assert any(e.name == "alert.state" for s in windows for e in s.events)
    assert all("test-no-credentials" not in s.to_json() for s in spans)
    points = [p for r in reader.get_metrics_data().resource_metrics for s in r.scope_metrics
              for m in s.metrics for p in m.data.data_points]
    assert sum(p.value for p in points) == len(rows)*len(objectives)
    assert all(set(p.attributes) == {"service.name", "deployment.environment.name", "app.health",
                                      "app.slo.name", "app.slo.status"} for p in points)
