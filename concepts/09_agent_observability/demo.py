"""Deterministic synthetic workflow replay. No provider or external tools."""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from decimal import Decimal

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider
from .agent_metrics import aggregate
from .agent_runner import run_agent
from .execution_budget import Budget
from .trajectory_evaluator import evaluate

SCENARIOS = {
    "success": {}, "retry": {}, "permanent": {}, "denied": {}, "loop": {}, "progress": {},
    "step_limit": {"max_steps": 4}, "llm_limit": {"max_llm_calls": 1},
    "tool_limit": {"max_tool_calls": 1}, "token_limit": {"max_tokens": 110},
    "cost_limit": {"max_cost": Decimal("0.0005")}, "timeout": {"max_duration_ms": 30},
    "invalid": {}, "delegation": {}, "child_failure": {}, "inefficient": {}, "cancelled": {},
}


def replay(tracer):
    runs, scenarios = [], {}
    for name, limits in SCENARIOS.items():
        budget = Budget(**limits)
        run = run_agent(tracer, name, budget)
        runs.append(run)
        metrics = aggregate([run])
        scenarios[name] = {"budget": asdict(budget), "execution": asdict(run),
                           "evaluation": evaluate(run),
                           "totals": {key: metrics[key] for key in
                                      ("steps", "llm_calls", "tool_attempts", "known_tokens", "known_cost_usd")}}
    return {"notice": "Fictional agents, simulated token counts, illustrative USD prices and synthetic ms.",
            "scenarios": scenarios, "metrics": aggregate(runs, len(SCENARIOS))}


def display(report):
    print(report["notice"])
    print("scenario       steps LLM tools tokens     USD     ms  path   termination")
    for name, scenario in report["scenarios"].items():
        run, totals = scenario["execution"], scenario["totals"]
        path = "pass" if scenario["evaluation"]["trajectory"]["passed"] else "fail"
        print(f"{name:14} {totals['steps']:4} {totals['llm_calls']:3} {totals['tool_attempts']:4}"
              f" {totals['known_tokens']:5} {totals['known_cost_usd']:9.6f} {run['duration_ms']:5.0f}"
              f"  {path}   {run['outcome']['reason']}")
    for name in ("success", "retry", "delegation"):
        print(name, " -> ".join(s["kind"] for s in report["scenarios"][name]["execution"]["steps"]))
    print(json.dumps(report["metrics"], default=str, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "agent-demo")
    try:
        report = replay(provider.get_tracer("agents"))
        spans = exporter.get_finished_spans()
        report["span_counts"] = dict(Counter(s.name for s in spans))
        report["measured_local_root_span_ms"] = {
            s.attributes["app.agent.run_id"]: (s.end_time - s.start_time) / 1_000_000
            for s in spans if s.name == "agent.run" and s.parent is None
        }
    finally:
        provider.shutdown()
    if args.json:
        print(json.dumps(report, default=str, indent=2))
    else:
        display(report)


if __name__ == "__main__":
    main()
