import asyncio
from dataclasses import replace
from importlib import import_module

import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider

demo = import_module("concepts.04_latency_monitoring.demo")
latency = import_module("concepts.04_latency_monitoring.latency_monitoring")


@pytest.mark.parametrize("error,status", [
    (None, "success"), (ValueError, "failed"), (TimeoutError, "timed_out"),
    (asyncio.CancelledError, "cancelled"),
])
def test_recorder(error, status):
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "test")
    meters = MeterProvider(metric_readers=[InMemoryMetricReader()])
    ticks = iter([1, 1.125])
    recorder = latency.Recorder(provider.get_tracer("test"), meters.get_meter("test"),
                                clock=lambda: next(ticks))
    try:
        def execute():
            with recorder.measure("r", "retrieval", "a"):
                if error:
                    raise error()

        if error:
            with pytest.raises(error):
                execute()
        else:
            execute()
        row, = recorder.records
        assert row.status == status and row.duration_ms == 125
        assert row.started_at.utcoffset().total_seconds() == 0
        assert row.trace_id == format(exporter.get_finished_spans()[0].context.trace_id, "032x")
    finally:
        provider.shutdown()
        meters.shutdown()


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf")])
def test_bad_duration(bad):
    with pytest.raises(ValueError):
        replace(demo.synthetic_request("r")[0], duration_ms=bad)


def test_percentiles():
    root = demo.synthetic_request("r")[-1]
    rows = [replace(root, duration_ms=i) for i in range(100, 0, -1)]
    summary = latency.summarize(rows)
    assert [summary[f"p{p}_ms"] for p in (50, 95, 99)] == [50, 95, 99]
    assert summary["average_ms"] == 50.5
    assert latency.summarize([])["p50_ms"] is None
    assert latency.summarize([root])["p99_ms"] == root.duration_ms


def test_chunk_content_and_speed():
    result = demo.synthetic()["streams"]["chunks"]
    assert result["first_chunk_ms"] == 10
    assert result["first_content_ms"] == 40
    assert result["generation_ms"] == 100 and result["completion_ms"] == 110
    assert result["inter_chunk_ms"] == [30, 30, 30]
    assert "ttft_ms" not in result and "inter_token_ms" not in result
    assert result["avg_ms_per_output_token"] == 10
    assert result["output_tokens_per_second"] == 100


def test_token_timing():
    tokens = demo.synthetic()["streams"]["tokens"]
    assert tokens["ttft_ms"] == 40
    assert tokens["inter_token_ms"] == [20, 20]
    assert tokens["avg_ms_per_output_token"] == 20
    assert tokens["output_tokens_per_second"] == 50


@pytest.mark.parametrize("events,count,status,first", [
    ([], 0, "success", None),
    ([(10, "")], None, "failed", None),
    ([(10, "a")], 1, "success", 10),
    ([(10, "a"), (20, "b")], None, "success", 10),
    ([(10, "a"), (20, "b")], 2, "interrupted", 10),
])
def test_missing_stream_metrics(events, count, status, first):
    result = demo.synthetic_stream(events, 30, count, status=status, token_level=count == 1)
    assert result["first_content_ms"] == first
    assert result["output_tokens_per_second"] is None
    assert result["avg_ms_per_output_token"] is None
    if status != "success":
        assert result["completion_ms"] is None and result["generation_ms"] is None


def test_retry_and_overlap():
    retry = demo.synthetic_request("retry", retry=True)
    report = latency.aggregate(retry)
    assert report["requests"]["count"] == 1
    assert report["by_operation"]["backoff"]["average_ms"] == 20
    assert report["by_model"]["mock-small"]["timed_out"] == 1
    assert retry[-1].duration_ms - demo.synthetic_request("normal")[-1].duration_ms == 50
    parallel = demo.synthetic_request("parallel", parallel=True)
    assert parallel[0].started_at == parallel[1].started_at
    assert parallel[-1].duration_ms == 90 < sum(r.duration_ms for r in parallel[:-1])


def test_budgets():
    checks = latency.check_budgets(demo.synthetic_request("slow", generation=240),
                                   {"llm_generation": 150, "request": 180, "retrieval": 20})
    assert [r["remaining_ms"] for r in checks] == [0, -90, -105]
    assert [r["violated"] for r in checks] == [False, True, True]


def test_telemetry(monkeypatch):
    monkeypatch.setattr(demo.time, "sleep", lambda _: None)
    local = demo.measured()
    assert len(local["histograms"]) == len(local["spans"]) == 6
    assert len({r["trace_id"] for r in local["records"]}) == 1
    assert local["spans"][-1]["name"] == "request"
    for span in local["spans"]:
        assert span["duration_ms"] >= 0
        if span["name"] == "llm_generation":
            assert span["attributes"]["gen_ai.response.time_to_first_chunk"] >= 0
    for point in local["histograms"]:
        assert point["unit"] == "ms"
        assert sum(point["buckets"]) == point["count"] == 1
        assert set(point["labels"]) == {"app.operation", "app.status"}
