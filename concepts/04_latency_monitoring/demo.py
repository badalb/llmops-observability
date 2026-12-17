"""Small measured mock run plus deterministic, explicitly synthetic timelines."""

import argparse
import json
import time
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider
from .latency_monitoring import LatencyRecord, Recorder, aggregate, check_budgets
from .streaming_latency import StreamTracker


def measured():
    exporter, reader = InMemorySpanExporter(), InMemoryMetricReader()
    provider = create_provider(exporter, "latency-demo")
    meters = MeterProvider(metric_readers=[reader], shutdown_on_exit=False)
    recorder = Recorder(provider.get_tracer("rag"), meters.get_meter("rag"))
    try:
        with recorder.measure("local", "request", "root"):
            for operation, delay in [("retrieval", .003), ("context_building", .001),
                                     ("tool_execution", .002)]:
                with recorder.measure("local", operation, operation):
                    time.sleep(delay)
            with recorder.measure("local", "llm_generation", "generate", "mock-small") as span:
                stream = StreamTracker()
                time.sleep(.004)
                stream.chunk("first")
                time.sleep(.003)
                stream.chunk("second")
                metrics = stream.finish()
                span.set_attribute("gen_ai.response.time_to_first_chunk",
                                   metrics["first_chunk_ms"] / 1000)
            with recorder.measure("local", "response_validation", "validate"):
                time.sleep(.001)
        points = []
        for resource in reader.get_metrics_data().resource_metrics:
            for scope in resource.scope_metrics:
                for metric in scope.metrics:
                    for point in metric.data.data_points:
                        points.append({"metric": metric.name, "unit": metric.unit,
                                       "labels": dict(point.attributes), "count": point.count,
                                       "sum": point.sum, "bounds": point.explicit_bounds,
                                       "buckets": point.bucket_counts})
        spans = [{"name": s.name, "duration_ms": (s.end_time - s.start_time) / 1e6,
                  "attributes": dict(s.attributes)} for s in exporter.get_finished_spans()]
        return {"records": [asdict(r) for r in recorder.records], "stream": metrics,
                "spans": spans, "histograms": points}
    finally:
        meters.shutdown()
        provider.shutdown()


def synthetic_request(name, retrieval=20, generation=60, *, retry=False, parallel=False):
    start = datetime(2025, 1, 1, tzinfo=UTC)
    rows = []

    def stage(operation, offset, duration, status="success"):
        rows.append(LatencyRecord(
            name, operation, f"{name}-{len(rows)}", start + timedelta(milliseconds=offset),
            duration, status, "mock-small" if operation == "llm_generation" else None,
            execution_mode="synthetic",
        ))
        return offset + duration

    retrieved = stage("retrieval", 0, retrieval)
    tool_done = stage("tool_execution", 0 if parallel else retrieved, 15)
    ready = stage("context_building", max(retrieved, tool_done), 5)
    if retry:
        failed = stage("llm_generation", ready, 30, "timed_out")
        ready = stage("backoff", failed, 20)
    answer = stage("llm_generation", ready, generation)
    end = stage("response_validation", answer, 5)
    stage("request", 0, end)
    return rows


def synthetic_stream(events, end, tokens=None, *, token_level=False, status="success"):
    ticks = iter([0, *(ms / 1000 for ms, _ in events), end / 1000])
    tracker = StreamTracker(clock=lambda: next(ticks), token_level=token_level)
    for _, text in events:
        tracker.chunk(text)
    return tracker.finish(tokens, status)


def synthetic():
    scenarios = {
        "normal": synthetic_request("normal"),
        "slow_generation": synthetic_request("slow_generation", generation=240),
        "slow_retrieval": synthetic_request("slow_retrieval", retrieval=120),
        "parallel": synthetic_request("parallel", parallel=True),
        "retry": synthetic_request("retry", retry=True),
    }
    workload = []
    for i in range(100):
        workload.extend(synthetic_request(f"w{i}", retrieval=120 if 90 <= i < 96 else 20,
                                          generation=240 if i >= 96 else 60))
    limits = {"request": 180, "retrieval": 80, "llm_generation": 150}
    budgets = check_budgets([r for rows in scenarios.values() for r in rows], limits)
    durations = {key: rows[-1].duration_ms for key, rows in scenarios.items()}
    return {
        "scenarios": {key: [asdict(r) for r in rows] for key, rows in scenarios.items()},
        "end_to_end_ms": durations,
        "parallel_savings_ms": durations["normal"] - durations["parallel"],
        "retry_overhead_ms": durations["retry"] - durations["normal"],
        "streams": {
            "chunks": synthetic_stream([(10, ""), (40, "ab"), (70, "cd"), (100, "ef")], 110, 7),
            "tokens": synthetic_stream([(40, "a"), (60, "b"), (80, "c")], 90, 3, token_level=True),
            "interrupted": synthetic_stream([(30, "partial")], 55, status="interrupted"),
        },
        "workload_100": aggregate(workload),
        "budget_checks": budgets,
        "violations": [check for check in budgets if check["violated"]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true", help="Include all records and telemetry")
    args = parser.parse_args()
    local, replay = measured(), synthetic()
    if not args.json:
        local = {r["operation"]: round(r["duration_ms"], 3) for r in local["records"]}
        local = {"durations_ms": local}
        replay["components_ms"] = {
            name: [(row["operation"], row["duration_ms"]) for row in rows[:-1]]
            for name, rows in replay.pop("scenarios").items()
        }
        replay.pop("budget_checks")
        replay["workload_100"] = replay["workload_100"]["requests"]
    print(json.dumps({"measured_local_mock": local, "synthetic": replay},
                     default=str, indent=2))


if __name__ == "__main__":
    main()
