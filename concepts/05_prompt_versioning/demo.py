"""Offline lifecycle replay with fictional evidence and fixed deployment times."""

import json
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.config import Settings
from common.telemetry import create_provider
from .deployment_manager import DeploymentManager, route
from .prompt_registry import Registry
from .prompt_renderer import render

NAME = "incident_rca"
INPUTS = {
    "incident_summary": "Fictional checkout delays at Northwind Station",
    "retrieved_evidence": "Queue depth rose after a worker restart.",
    "investigation_question": "Which observation would test the backlog hypothesis?",
}


def expect_rejection(action):
    try:
        action()
    except ValueError as exc:
        return str(exc)
    raise AssertionError("Invalid input was accepted")


def run_demo(tracer):
    registry = Registry.load()
    versions = registry.versions(NAME)
    explicit = registry.get(NAME, "1.1")
    system, user = render(explicit, INPUTS)
    missing = expect_rejection(lambda: render(explicit, {}))
    conflict = expect_rejection(lambda: registry.register(replace(explicit, model="other")))

    times = iter(datetime(2025, 1, 4, tzinfo=UTC) + timedelta(minutes=i) for i in range(5))
    manager = DeploymentManager(registry, clock=lambda: next(times))
    manager.promote(NAME, "development", "1.2", "Explore checklist")
    manager.promote(NAME, "production", "1.0", "Initial release")
    manager.promote(NAME, "staging", "1.1", "Stage evidence-linked template")
    stable = manager.resolve(NAME, "production")
    candidate = manager.resolve(NAME, "staging")

    allocations = {}
    for percent in (0, 10, 50, 100):
        seen = set()
        count = 0
        for i in range(1000):
            prompt, variant = route(stable, candidate, f"session-{i}", percent)
            count += variant == "canary"
            if percent == 10 and variant not in seen:
                # Trace one example of each decision without exposing the routing key.
                seen.add(variant)
                settings = Settings(execution_mode="mock", model=prompt.model, api_key=None)
                with tracer.start_as_current_span("prompt.render", record_exception=False,
                                                  set_status_on_exception=False) as span:
                    span.set_attributes({
                        "gen_ai.prompt.name": prompt.name,
                        "gen_ai.request.model": settings.model,
                        "app.prompt.version": prompt.version,
                        "app.prompt.sha256": prompt.content_hash,
                        "app.prompt.variant": variant,
                        "app.execution.mode": settings.execution_mode,
                        "deployment.environment.name": "production",
                    })
                    render(prompt, INPUTS)
        allocations[f"{percent}%"] = {"stable": 1000 - count, "canary": count}

    manager.promote(NAME, "production", candidate.version, "Demonstrate explicit promotion")
    manager.rollback(NAME, "production", "Practice restoring previous release")
    return {
        "scenario": "Offline lifecycle simulation. No inference or quality evaluation.",
        "versions": {v: registry.get(NAME, v).content_hash for v in versions},
        "render": {"version": explicit.version, "system_characters": len(system),
                   "user_characters": len(user)},
        "rejections": {"missing": missing, "conflict": conflict},
        "canary_before_promotion": allocations,
        "deployments": [asdict(event) for event in manager.history],
        "final_aliases": {env: manager.resolve(NAME, env).version
                          for env in ("development", "staging", "production")},
    }


def main():
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "prompt-demo")
    try:
        result = run_demo(provider.get_tracer("prompt.demo"))
        result["span_attributes"] = [dict(s.attributes) for s in exporter.get_finished_spans()]
        print(json.dumps(result, default=lambda dt: dt.isoformat(), indent=2))
    finally:
        provider.shutdown()


if __name__ == "__main__":
    main()
