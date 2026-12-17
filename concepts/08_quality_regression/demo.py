"""Fictional fixture changes flow through the Phase 6 scorer and Phase 7 store."""

import argparse
import json
from dataclasses import replace
from importlib import import_module
from pathlib import Path

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider
from .baseline_manager import BaselineManager, EvaluationStore
from .quality_gate import load_policy
from .regression_report import report

evaluation = import_module("concepts.07_continuous_evaluation.evaluation_orchestrator")


class Scenario(evaluation.FixtureAdapter):
    def execute(self, model, example_id, messages, generation):
        result = super().execute(model, example_id, messages, generation)
        scenario = self.config.config_id
        if scenario == "critical" and example_id == "t04":
            return replace(result, response='{"service":"Maple","replicas":"4"}')
        if scenario == "cost":
            return replace(result, usage=replace(result.usage, input_tokens=result.usage.input_tokens + 200))
        if scenario in ("latency", "warning"):
            return replace(result, duration_ms=result.duration_ms + (100 if scenario == "latency" else 30))
        if scenario == "missing" and example_id in ("t02", "t06"):
            return replace(result, response=None)
        return result


def replay(store, tracer):
    manager = BaselineManager(store)
    policy = load_policy()
    config = evaluation.Config("baseline", "v1", evaluation.runner.fingerprint(evaluation.dataset("v1")))
    baseline = evaluation.execute(config, store, tracer)
    initial = manager.approve(baseline["run_id"], "Reviewed fictional v1 reference")
    approved = manager.approved()
    scenarios = {
        "improved": {}, "overall": {"application_version": "degraded"},
        "critical": {}, "cost": {}, "latency": {}, "warning": {}, "missing": {},
        "outage": {"application_version": "outage"}, "partial": {},
        "small_sample": {},
        "incompatible": {"dataset_version": "v2",
                         "dataset_sha256": evaluation.runner.fingerprint(evaluation.dataset("v2"))},
    }
    results = {}
    for name, overrides in scenarios.items():
        candidate = replace(config, config_id=name, prompt_version="1.1", **overrides)
        run = evaluation.execute(candidate, store, tracer, fixture_class=Scenario,
                                 stop_after=8 if name == "partial" else None)
        active = dict(policy, minimum_evaluated=20, version="minimum-20") if name == "small_sample" else policy
        results[name] = report(approved, store.load(run["run_id"]), active, tracer)
    assert manager.approved()["run_id"] == initial["run_id"]
    replacement = manager.approve(results["improved"]["candidate_id"],
                                  "Separate simulated reviewer approval after inspection")
    return {"notice": "Fictional fixtures, synthetic latency, illustrative prices and policy",
            "approvals": [initial, replacement], "scenarios": results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", type=Path, default=Path(".evaluation_runs") / "phase8")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "regression-demo")
    try:
        result = replay(EvaluationStore(args.store), provider.get_tracer("gate"))
        result["gate_spans"] = sum(s.name == "quality_gate" for s in exporter.get_finished_spans())
    finally:
        provider.shutdown()
    if args.json:
        print(json.dumps(result, indent=2))
        return
    print(result["notice"])
    print("Scenario       success  delta pp   decision       checks needing attention")
    for name, item in result["scenarios"].items():
        metric = item["analysis"]["metrics"].get("task_success_rate")
        rates = f"{metric['candidate']:7.1%}  {metric['change_pp']:+8.2f}" if metric else "    n/a       n/a"
        issues = ", ".join(c["name"] for c in item["checks"] if c["result"] != "pass")
        print(f"{name:14} {rates}   {item['decision']:14} {issues}")
    print("Approved IDs in order", *(event["run_id"] for event in result["approvals"]))
    print("Store", args.store)


if __name__ == "__main__":
    main()
