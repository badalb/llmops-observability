"""Run the offline comparison or opt in to a bounded live run."""

import argparse
import json
from dataclasses import asdict, is_dataclass
from datetime import datetime
from decimal import Decimal

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.config import load_settings
from common.telemetry import create_provider
from .benchmark_runner import Config, run
from .evaluator import load_dataset
from .model_adapter import LiveAdapter, MODELS, MockAdapter


def serialize(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(type(value).__name__)


def display(report):
    print(report["notice"])
    print("model         pass/n   done fail miss  in/out      USD total / success    ms P50/P95/P99")
    for name, row in report["models"].items():
        print(f"{name:13} {row['successful_tasks']:2}/{row['expected']:<4} {row['completed']:4}"
              f" {row['failed']:4} {row['missing']:4}  {row['input_tokens']}/{row['output_tokens']}"
              f"  {row['known_cost_usd']} / {row['cost_per_success_usd']}"
              f"  {row['p50_ms']}/{row['p95_ms']}/{row['p99_ms']}")
        print("  ", " ".join(f"{k}={v['successful_tasks']}/{v['expected']}"
                             for k, v in report["by_category"][name].items()))
    print("Pareto frontier", report["pareto"])
    print("Required: success >= 85%, completion >= 90%, P95 <= 300 ms, mean <= USD 0.001")
    selected = report["selected"]
    if selected:
        row = report["models"][selected]
        print(f"Lowest eligible mean cost: {selected} at USD {row['average_cost_usd']:.8f}, "
              f"{row['success_rate']:.1%} success, {row['completion_rate']:.1%} completion, "
              f"P95 {row['p95_ms']} ms")
    else:
        print("No eligible model with complete metrics")
    print("With P95 <= 1 ms", report["strict_p95_1ms_selection"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--model", action="append")
    parser.add_argument("--max-examples", type=int)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.live and (not args.model or args.max_examples is None or args.max_calls is None):
        parser.error("Live runs require --model, --max-examples and --max-calls")
    if not args.live and any(m not in MODELS for m in args.model or []):
        parser.error("Unknown mock model")
    try:
        config = Config(tuple(args.model or MODELS),
                        18 if args.max_examples is None else args.max_examples,
                        54 if args.max_calls is None else args.max_calls,
                        "live" if args.live else "mock")
        adapter = LiveAdapter(load_settings(), config.max_calls) if args.live else MockAdapter()
    except ValueError as exc:
        parser.error(str(exc))
    provider = create_provider(InMemorySpanExporter(), "benchmark-demo")
    try:
        report = run(load_dataset(), adapter, provider.get_tracer("benchmark"), config)
        if args.json:
            print(json.dumps(report, default=serialize, indent=2))
        else:
            display(report)
    finally:
        provider.shutdown()


if __name__ == "__main__":
    main()
