from datetime import UTC
from importlib import import_module

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider

demo = import_module("concepts.02_token_monitoring.demo")
TokenUsage = demo.TokenUsage


@pytest.fixture
def run():
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "test-tokens")
    try:
        collector = demo.run_demo(provider.get_tracer("test"))
        yield collector, exporter.get_finished_spans()
    finally:
        provider.shutdown()


def test_total_includes_breakdowns_once():
    assert TokenUsage("provider_reported", 20, 12, 10, 5).total_tokens == 32
    assert TokenUsage("estimated", 0, 0).total_tokens == 0
    assert demo.estimate_tokens("12345") == 2


@pytest.mark.parametrize("counts", [
    (-1, 2), (1, -2), (1, 2, -1), (1, 2, 0, -1),
    (1, 2, 2), (1, 2, 1, 3), (None, 1), (1.5, 2),
])
def test_invalid_counts(counts):
    with pytest.raises(ValueError):
        TokenUsage("provider_reported", *counts)


def test_aggregation(run):
    collector, _ = run
    report = collector.report()
    assert report["overall"]["total_tokens"] == 630
    assert report["overall"]["average_tokens_per_known_call"] == 126
    for key, expected in {
        "by_request": {"r1": 310, "r2": 320, "r3": None},
        "by_tenant": {"alpha": 310, "beta": 320},
        "by_model": {"small": 250, "large": 380},
        "by_source": {"estimated": 120, "provider_reported": 510, "unknown": None},
    }.items():
        assert {k: v["total_tokens"] for k, v in report[key].items()} == expected


def test_redelivery_and_retry(run):
    collector, _ = run
    assert collector.duplicates == 1
    assert len(collector.events) == 6
    attempts = [e for e in collector.events.values() if e.operation == "extract"]
    assert len({e.attempt_id for e in attempts}) == 2
    assert sum(e.usage.total_tokens for e in attempts) == 200
    assert all(e.timestamp.tzinfo == UTC for e in attempts)


def test_missing_usage(run):
    collector, _ = run
    assert collector.report()["overall"]["unknown_calls"] == 1
    assert collector.report()["by_tenant"]["alpha"]["unknown_calls"] == 1
    assert TokenUsage("unknown").total_tokens is None
    with pytest.raises(ValueError):
        TokenUsage("unknown", 0, 0)


def test_telemetry(run):
    collector, spans = run
    calls = {s.attributes["app.attempt.id"]: s for s in spans if s.name == "llm_generation"}
    assert len(calls) == 6
    for event in collector.events.values():
        span = calls[event.attempt_id]
        attrs = span.attributes
        assert event.trace_id == f"{span.context.trace_id:032x}"
        assert attrs["gen_ai.request.model"] == event.model
        assert attrs["app.usage.source"] == event.usage.usage_source
        if event.usage.usage_source == "unknown":
            assert "gen_ai.usage.input_tokens" not in attrs
            assert "gen_ai.usage.output_tokens" not in attrs
        else:
            assert attrs["gen_ai.usage.input_tokens"] == event.usage.input_tokens
            assert attrs["gen_ai.usage.output_tokens"] == event.usage.output_tokens


def test_empty_report():
    report = demo.UsageCollector().report()
    assert report["by_request"] == {}
    assert report["overall"]["known_calls"] == 0
    assert report["overall"]["average_tokens_per_known_call"] is None
