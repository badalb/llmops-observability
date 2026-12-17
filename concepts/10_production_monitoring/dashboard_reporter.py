from dataclasses import asdict
from datetime import datetime
from decimal import Decimal

from .error_budget import calculate
from .health_evaluator import classify
from .incident_correlator import correlate
from .slo_evaluator import evaluate


def encode(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    raise TypeError(type(value).__name__)


def tenant_summary(snapshot, objectives):
    slos = evaluate(snapshot, objectives)
    return {"health": classify(snapshot, slos)[0], "requests": snapshot.operational["attempted"],
            "quality": snapshot.quality, "financial": snapshot.financial,
            "slo_status": {k: v["status"] for k, v in slos.items()}}


def dashboard(snapshot, objectives, engine, changes, tenants, tracer, counter):
    slos = evaluate(snapshot, objectives)
    budgets = {key: calculate(snapshot.indicators[key], objectives[key])
               for key in ("completion_rate", "task_success")}
    health, dimensions = classify(snapshot, slos)
    alerts = engine.update(snapshot, slos, budgets)
    window = snapshot.window
    with tracer.start_as_current_span("monitoring.window") as span:
        labels = {"service.name": snapshot.application, "deployment.environment.name": snapshot.environment,
                  "app.health": health.value}
        span.set_attributes({**labels, "app.window.start": window.start.isoformat(),
                             "app.window.end": window.end.isoformat(), "app.source": snapshot.source,
                             "app.workloads": snapshot.metadata["workload"],
                             "app.models": snapshot.metadata["model"]})
        for workload in snapshot.metadata["workload"]:
            span.add_event("workload.observed", {"app.workload.category": workload})
        for model in snapshot.metadata["model"]:
            span.add_event("model.observed", {"gen_ai.request.model": model})
        for key, item in slos.items():
            attrs = {"app.slo.name": key, "app.slo.status": item["status"]}
            counter.add(1, {**labels, **attrs})
            span.add_event("slo.checked", attrs)
        for alert in alerts:
            span.add_event("alert.state", {"app.alert.name": alert["name"],
                                           "app.alert.severity": alert["severity"],
                                           "app.alert.state": alert["state"].value})
    return {
        "window": asdict(window), "source": snapshot.source, "application": snapshot.application,
        "environment": snapshot.environment, "configuration": snapshot.metadata,
        "health": health, "dimensions": dimensions, "telemetry_complete": snapshot.complete,
        "operational": snapshot.operational, "quality": snapshot.quality,
        "financial": snapshot.financial, "agents": snapshot.agents, "security": snapshot.security,
        "slos": slos, "error_budgets": {k: asdict(v) for k, v in budgets.items()},
        "alerts": alerts, "tenants": tenants,
        "changes": [asdict(c) for c in changes if window.start <= c.timestamp < window.end],
        "investigation": [asdict(c) for c in correlate(snapshot, slos, changes)],
    }


def display(report):
    print(report["notice"])
    print("Window              Health    Done    Task   P95   USD/request  Alerts")
    for row in report["windows"]:
        op = row["operational"]
        def fmt(value, spec):
            return format(value, spec) if value is not None else "—"
        states = " ".join(f"{a['name']}={a['state']}" for a in row["alerts"])
        print(f"{row['scenario']:19} {row['health']:9} {fmt(op['completion_rate'],'.0%'):>5} "
              f"{fmt(row['quality']['task_success'],'.0%'):>6} {fmt(op['p95_ms'],'.0f'):>5} "
              f"{fmt(row['financial']['average_cost_usd'],'.6f'):>12}  {states}")
        if row["scenario"] == "tenant_skew":
            for name, tenant in row["tenants"].items():
                print("  ", name, tenant["health"], tenant["quality"]["task_success"],
                      tenant["financial"]["average_cost_usd"])
    for row in report["windows"]:
        if row["scenario"] in ("healthy", "provider_failure", "agent_sustained"):
            budget = row["error_budgets"]["completion_rate"]
            print(row["scenario"], "remaining failures", budget["remaining"], "burn", budget["burn_rate"],
                  "tokens", row["financial"]["known_tokens"], "agent success", row["agents"]["task_success_rate"])
        if row["scenario"] == "prompt_change":
            for item in row["investigation"]:
                print("Hypothesis", item["observation"], item["hypothesis"])
    print("Offline evaluation coverage", report["offline_reference"]["coverage"])
    print("Telemetry", report["telemetry"])
