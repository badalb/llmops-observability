"""Run a finite offline replay. No scheduler, network or live configuration."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider
from .evaluation_analytics import compare, trends
from .evaluation_orchestrator import Config, dataset, evaluator, execute, runner
from .evaluation_store import EvaluationStore
from .sampling_policy import SamplingPolicy


def scenarios():
    baseline = Config("baseline", "v1", runner.fingerprint(dataset("v1")))
    prompt = replace(baseline, config_id="prompt", prompt_version="1.1", trigger="prompt_change")
    yield "baseline", baseline, None
    yield "repeat", baseline, None
    yield "prompt", prompt, None
    yield "deployment", replace(prompt, config_id="deployment", trigger="deployment",
                                application_version="degraded"), None
    yield "outage", replace(prompt, config_id="outage", trigger="scheduled",
                            application_version="outage"), None
    yield "partial", replace(prompt, config_id="scheduled", trigger="scheduled"), 8
    yield "failed", replace(prompt, config_id="scheduled", trigger="scheduled"), 0
    yield "new_dataset", replace(prompt, config_id="kb", trigger="knowledge_base_update",
                                 retrieval_id="kb-2", dataset_version="v2",
                                 dataset_sha256=runner.fingerprint(dataset("v2"))), None


def replay(store, tracer):
    runs = {}
    for name, config, limit in scenarios():
        result = execute(config, store, tracer, stop_after=limit)
        runs[name] = store.load(result["run_id"])
    comparisons = {f"{a}_to_{b}": compare(runs[a], runs[b]) for a, b in [
        ("baseline", "repeat"), ("baseline", "prompt"), ("prompt", "deployment"),
        ("prompt", "outage"), ("prompt", "partial"), ("prompt", "new_dataset")]}
    policy = SamplingPolicy(5, {"reasoning": 15}, {"abstention"}, 50)
    return {"notice": "Simulated responses, token usage, USD pricing, latency and sampling.",
            "history": trends(runs.values()), "comparisons": comparisons,
            "sampling": policy.simulate(evaluator.RULES)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", type=Path, default=Path(".evaluation_runs"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "continuous-evaluation")
    try:
        report = replay(EvaluationStore(args.store), provider.get_tracer("evaluation"))
        spans = exporter.get_finished_spans()
        report["span_counts"] = {key: sum(s.name == key for s in spans)
                                 for key in sorted({s.name for s in spans})}
    finally:
        provider.shutdown()
    if args.json:
        print(json.dumps(report, indent=2))
        return
    print(report["notice"])
    print("config       status    pass/plan  scored  quality  coverage  known USD  p95 ms")
    for row in report["history"]:
        m = row["metrics"]
        quality = f"{m['quality_pass_rate']:.1%}" if m["evaluated"] else "n/a"
        print(f"{row['config']['config_id']:12} {row['status']:10} {m['successful_tasks']:2}/{m['expected']}"
              f"      {m['evaluated']:2}    {quality:>6}    {m['coverage']:6.1%}"
              f"  {str(m['known_cost_usd']):>9}{' ' if m['cost_complete'] else '*'}  {m['p95_ms']}")
    print("* incomplete coverage of planned costs")
    for name, change in report["comparisons"].items():
        print(name, "success delta" if change["comparable"] else "excluded",
              change["delta"]["task_success_rate"] if change["comparable"] else change["exclusions"])
    print("Sampling", json.dumps(report["sampling"]))
    print("Spans", report["span_counts"])


if __name__ == "__main__":
    main()
