from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from importlib import import_module

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider

demo = import_module("concepts.03_cost_monitoring.demo")
cost = import_module("concepts.03_cost_monitoring.cost_monitoring")
pricing = import_module("concepts.03_cost_monitoring.pricing")


@pytest.fixture
def run():
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "test-cost")
    try:
        ledger, report = demo.run_demo(provider.get_tracer("test"))
        yield ledger, report, exporter.get_finished_spans()
    finally:
        provider.shutdown()


def test_cost_components_and_precision(run):
    ledger, report, _ = run
    answer = ledger.records["event-a2"]
    assert answer.input_cost == D("0.006")
    assert answer.cached_input_cost == D("0.0008")
    assert answer.output_cost == D("0.003")  # Includes 30 reasoning tokens.
    assert answer.total_cost == D("0.0098")
    assert answer.cache_savings == D("0.0032")
    small = ledger.records["event-a1"].event
    tiny = replace(small, usage=demo.tokens.TokenUsage("provider_reported", 1, 0, 1))
    assert cost.calculate(tiny, "mock", ledger.registry).total_cost == D("0.00000025")
    totals = report["overall"]["amounts"]["USD"]
    assert totals["average"] == D("0.00264")
    assert totals["calculated"] == D("0.01060")
    assert totals["estimated"] == D("0.00260")
    assert totals["input_including_cached"] + totals["output"] == D("0.01320")


@pytest.mark.parametrize("rate", ["-1", "NaN", "Infinity"])
def test_invalid_rate(rate):
    with pytest.raises(ValueError):
        replace(pricing.load_registry().prices[0], cached_per_million=D(rate))


def test_registry_boundaries():
    old, new, *_ = pricing.load_registry().prices
    registry = pricing.Registry([new, old])
    with pytest.raises(ValueError):
        pricing.Registry([old, replace(new, effective=old.effective)])
    with pytest.raises(ValueError):
        pricing.Registry([old, replace(new, version=old.version)])
    before = timedelta(microseconds=1)
    assert registry.resolve("mock", old.model, old.effective - before) is None
    assert registry.resolve("mock", old.model, new.effective - before) == old
    assert registry.resolve("mock", old.model, new.effective) == new
    assert registry.resolve("other", old.model, new.effective) is None


def test_incomplete_and_estimated(run):
    ledger, report, _ = run
    for key, status in [("event-a6", "unknown"), ("event-a7", "unpriced")]:
        assert ledger.records[key].status == status
        assert ledger.records[key].total_cost is None
    assert report["by_request_id"]["r3"] == {"amounts": {}, "unknown": 1, "unpriced": 1}
    assert ledger.records["event-a5"].status == "estimated"
    event = ledger.records["event-a1"].event
    missing = replace(event, usage=replace(event.usage, cached_input_tokens=None))
    row = cost.calculate(missing, "mock", ledger.registry)
    assert row.status == "estimated" and row.total_cost == D("0.00016")


def test_dedup_and_retry(run):
    ledger, report, _ = run
    assert report["duplicate_deliveries"] == 1
    assert len(ledger.records) == 7
    attempts = [r for r in ledger.records.values() if r.event.operation == "extract"]
    assert len({r.event.attempt_id for r in attempts}) == 2
    assert sum(r.total_cost for r in attempts) == D("0.00064")


@pytest.mark.parametrize("group,key,amount", [
    ("request_id", "r1", "0.00996"), ("tenant_id", "beta", "0.00324"),
    ("model", "mock-small", "0.00080"), ("operation", "extract", "0.00064"),
    ("pricing_version", "small-v1", "0.00016"), ("pricing_version", "small-v2", "0.00064"),
])
def test_groups(run, group, key, amount):
    _, report, _ = run
    assert report["by_" + group][key]["amounts"]["USD"]["known_total"] == D(amount)


def test_currency_isolation(run):
    ledger, _, _ = run
    usd = ledger.records["event-a1"]
    eur = replace(ledger.records["event-a2"], currency="EUR")
    summary = cost.summarize([usd, eur])
    assert summary["amounts"]["USD"]["known_total"] == usd.total_cost
    assert summary["amounts"]["EUR"]["known_total"] == eur.total_cost
    assert cost.budget(summary, "USD", D("1"))["incomplete"]


def test_budget(run):
    _, report, _ = run
    alpha, beta = (report["budgets"][t] for t in ("alpha", "beta"))
    assert alpha["status"] == "warning" and alpha["incomplete"]
    assert beta["status"] == "reached_or_exceeded"
    assert beta["calculated_percent"] == 128 and beta["estimated_percent"] == 520
    group = report["by_operation"]["extract"]
    assert cost.budget(group, "USD", D("0.0008"))["status"] == "warning"
    assert cost.budget(group, "USD", D("0.00064"))["status"] == "reached_or_exceeded"


def test_empty():
    report = cost.Ledger(pricing.Registry([])).report()
    assert report["overall"] == {"amounts": {}, "unknown": 0, "unpriced": 0}
    assert report["by_model"] == {}


def test_telemetry(run):
    _, _, spans = run
    attrs = [s.attributes for s in spans if s.name == "cost_calculation"]
    assert len(attrs) == 7
    assert attrs[0]["app.cost.amount"] == "0.00016"
    assert "app.cost.amount" not in attrs[-1]
    assert all("tenant" not in str(a) for a in attrs)
