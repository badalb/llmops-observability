"""Finite synthetic monitoring replay. Nothing is sent to a remote system."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from importlib import import_module
from tempfile import TemporaryDirectory

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider
from .alert_engine import AlertEngine
from .dashboard_reporter import dashboard, display, encode, tenant_summary
from .metric_aggregator import aggregate
from .monitoring_models import Change, Event, Window, tokens
from .slo_evaluator import load_policy

phase7 = import_module("concepts.07_continuous_evaluation.demo")
change = import_module("concepts.08_quality_regression.regression_analyzer").change
run_agent = import_module("concepts.09_agent_observability.agent_runner").run_agent
Budget = import_module("concepts.09_agent_observability.execution_budget").Budget
prompt_registry = import_module("concepts.05_prompt_versioning.prompt_registry").Registry.load()
cases = {c["category"]: c for c in phase7.dataset("v1")["examples"]}
START = datetime(2025, 3, 1, 12, tzinfo=UTC)
SCENARIOS = (
    "healthy", "transient", "normal", "prompt_change", "quality_sustained", "quality_repeat",
    "restored", "recovered", "tenant_skew", "cost_latency", "cost_sustained",
    "agent_failures", "agent_sustained", "budget_used", "provider_failure", "burn_sustained",
    "missing", "recovering", "resolved", "stale", "thin_sample", "security", "clean", "final",
)
CATEGORIES = ("evidence", "structured", "abstention", "classification")


def traffic(window, scenario):
    if scenario == "missing":
        return []
    degraded = scenario in ("prompt_change", "quality_sustained", "quality_repeat")
    expensive = scenario in ("cost_latency", "cost_sustained")
    slow = expensive or scenario == "transient"
    prompt = prompt_registry.get("incident_rca", "1.1" if degraded else "1.0")
    losses = {"budget_used": 1, "provider_failure": 10, "burn_sustained": 10}.get(scenario, 0)
    events = []
    for i in range(100):
        category = CATEGORIES[(i // 2) % 4]
        tenant = "alpha" if i < 80 else "beta"
        skew = scenario == "tenant_skew" and tenant == "beta"
        sampled = i % 2 == 0 and (scenario != "thin_sample" or i < 6)
        failed = i >= 100 - losses
        high = expensive or skew
        case = cases[category]
        passed = None
        if sampled:
            wrong = (degraded and category == "evidence") or (skew and i < 88)
            response = "{}" if wrong else json.dumps(FIXTURES[case["id"]])
            passed = phase7.evaluator.evaluate(case, response, "failed" if failed else "success")["passed"]
        age = 600 if scenario == "stale" else 5
        signals = ("authorization_denial", "policy_violation", "prompt_injection") if scenario == "security" and i == 0 else ()
        events.append(Event(
            f"{window.start.isoformat()}-{i}", window.start + timedelta(milliseconds=i * 500),
            category, "mock-medium" if expensive else "mock-small", prompt.version,
            "2.0" if expensive else "1.0", tenant, retrieval="kb-2" if degraded else "kb-1",
            status="timed_out" if failed else "success", retried=failed or i == 0,
            latency_ms=1000 if failed else (500 if slow else 150) + i,
            streaming=i % 2 == 0, ttft_ms=(180 if slow else 60) if i % 2 == 0 else None,
            usage=tokens.TokenUsage("provider_reported", 800 if high else 100, 20, 0),
            sampled=sampled, passed=passed,
            evaluated_at=window.end - timedelta(seconds=age) if sampled else None, security=signals,
        ))
    return events


FIXTURES = import_module("concepts.06_model_benchmarking.model_adapter").FIXTURES


def changes_at(window, name):
    changes = {
        "prompt_change": [("prompt_version", "1.0", "1.1"), ("retrieval", "kb-1", "kb-2")],
        "restored": [("prompt_version", "1.1", "1.0"), ("retrieval", "kb-2", "kb-1")],
        "cost_latency": [("model", "mock-small", "mock-medium"), ("application_version", "1.0", "2.0")],
        "agent_failures": [("model", "mock-medium", "mock-small"), ("application_version", "2.0", "1.0")],
        "provider_failure": [("provider", "normal", "simulated timeouts")],
        "recovering": [("provider", "simulated timeouts", "normal")],
    }
    return [Change(window.start, kind, "evidence", old, new) for kind, old, new in changes.get(name, [])]


def replay(tracer, meter):
    objectives, rules, limit = load_policy()
    counter = meter.create_counter("app.slo.checks", unit="1")
    engine = AlertEngine(rules)
    with TemporaryDirectory() as temp:
        store = phase7.EvaluationStore(temp)
        config = next(phase7.scenarios())[1]
        phase7.execute(config, store, tracer, clock=lambda: START)
        offline = store.latest_completed()["metrics"]
    windows, changes = [], []
    for i, name in enumerate(SCENARIOS):
        start = START + timedelta(minutes=i)
        window = Window(start, start + timedelta(minutes=1))
        events = traffic(window, name)
        changes.extend(changes_at(window, name))
        agents = []
        if events:
            if name in ("agent_failures", "agent_sustained"):
                agents = [run_agent(tracer, "loop"), run_agent(tracer, "permanent"),
                          run_agent(tracer, budget=Budget(max_steps=2))]
            else:
                agents = [run_agent(tracer, "delegation"), run_agent(tracer, "retry")]
        snapshot = aggregate(events, window, expected=100, agents=agents, budget_usd=limit)
        tenants = {tenant: tenant_summary(aggregate(events, window, tenant=tenant, expected=count,
                                                   budget_usd=limit), objectives)
                   for tenant, count in (("alpha", 80), ("beta", 20))}
        row = dashboard(snapshot, objectives, engine, changes, tenants, tracer, counter)
        row["scenario"] = name
        row["approved_restoration_simulated"] = name == "restored"
        row["task_change_from_healthy"] = change(windows[0]["quality"]["task_success"] if windows else
                                                  snapshot.quality["task_success"], snapshot.quality["task_success"])
        windows.append(row)
    return {"notice": "Synthetic replay only. Simulated security signals, latency, USD rates and changes. No notifications.",
            "offline_reference": offline, "windows": windows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    exporter, reader = InMemorySpanExporter(), InMemoryMetricReader()
    provider = create_provider(exporter, "support")
    meters = MeterProvider(metric_readers=[reader], shutdown_on_exit=False)
    try:
        result = replay(provider.get_tracer("production"), meters.get_meter("production"))
        spans = exporter.get_finished_spans()
        points = [p for resource in reader.get_metrics_data().resource_metrics
                  for scope in resource.scope_metrics for metric in scope.metrics for p in metric.data.data_points]
        result["telemetry"] = {"monitoring_spans": sum(s.name == "monitoring.window" for s in spans),
                               "all_spans": len(spans), "slo_checks": sum(p.value for p in points),
                               "metric_series": len(points)}
    finally:
        meters.shutdown()
        provider.shutdown()
    if args.json:
        print(json.dumps(result, default=encode, indent=2, allow_nan=False))
    else:
        display(result)


if __name__ == "__main__":
    main()
