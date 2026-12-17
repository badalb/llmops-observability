"""Offline replay of synthetic usage. Run with --json for the complete ledger."""

import argparse
import json
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import format_trace_id

from common.telemetry import create_provider
from .cost_monitoring import Ledger, UsageEvent, budget, tokens
from .pricing import load_registry

NOTICE = "Simulated usage and illustrative USD pricing. No live calls or invoices."


def run_demo(tracer):
    ledger = Ledger(load_registry())
    usage = tokens.TokenUsage
    reported = "provider_reported"

    def call(attempt, model, operation, counts):
        with tracer.start_as_current_span("cost_calculation") as span:
            event = UsageEvent(
                request, tenant, model, operation, attempt, counts,
                timestamp=timestamp, event_id=f"event-{attempt}",
                trace_id=format_trace_id(span.get_span_context().trace_id),
            )
            row = ledger.record(event, "mock")
            span.set_attributes({
                "app.cost.status": row.status,
                "app.cost.model": model,
                "app.cost.version": row.pricing_version or "unresolved",
            })
            if row.total_cost is not None:
                span.set_attribute("app.cost.amount", str(row.total_cost))
                span.set_attribute("app.cost.currency", row.currency)
            return event

    # Replay one reporting period spanning the February rate change.
    for request, tenant, timestamp in [
        ("r1", "alpha", datetime(2025, 1, 31, tzinfo=UTC)),
        ("r2", "beta", datetime(2025, 2, 1, tzinfo=UTC)),
        ("r3", "alpha", datetime(2025, 2, 2, tzinfo=UTC)),
    ]:
        with tracer.start_as_current_span("request"):
            if request == "r1":
                first = call("a1", "mock-small", "rewrite", usage(reported, 100, 20, 0))
                ledger.record(first, "mock")
                call("a2", "mock-large", "answer", usage(reported, 1000, 100, 400, 30))
            elif request == "r2":
                # Invalid structured output followed by a genuine retry.
                call("a3", "mock-small", "extract", usage(reported, 100, 20, 0))
                call("a4", "mock-small", "extract", usage(reported, 100, 20, 0))
                call("a5", "mock-medium", "summarize", usage("estimated", 500, 50))
            else:
                call("a6", "mock-large", "stream", usage("unknown"))
                call("a7", "mock-new", "classify", usage(reported, 80, 10, 0))

    report = ledger.report()
    limits = {"alpha": Decimal("0.012"), "beta": Decimal("0.0005")}
    report["budgets"] = {key: budget(report["by_tenant_id"][key], "USD", limit)
                         for key, limit in limits.items()}
    return ledger, report


def json_value(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(type(value).__name__)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    provider = create_provider(InMemorySpanExporter(), "cost-demo")
    try:
        ledger, report = run_demo(provider.get_tracer("cost.demo"))
    finally:
        provider.shutdown()
    if args.json:
        print(json.dumps({"notice": NOTICE, "records": [asdict(r) for r in ledger.records.values()],
                          **report}, default=json_value, indent=2))
        return
    print(NOTICE)
    for row in ledger.records.values():
        print(row.event.attempt_id, row.event.operation, row.pricing_version or "-",
              row.status, row.total_cost if row.total_cost is not None else "-")
    for key, groups in report.items():
        if key.startswith("by_"):
            print(key, {k: str(v["amounts"].get("USD", {}).get("known_total", "n/a"))
                        for k, v in groups.items()})
    print("Duplicates ignored", report["duplicate_deliveries"])
    print(json.dumps({key: report[key] for key in ("overall", "budgets")}, default=json_value, indent=2))


if __name__ == "__main__":
    main()
