"""Deterministic simulated workload with fresh correlation IDs and UTC timestamps."""

import json
from dataclasses import asdict

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode, Tracer, format_trace_id

from common.telemetry import create_provider
from .token_usage import TokenUsage, UsageCollector, UsageEvent, estimate_tokens


def run_demo(tracer: Tracer) -> UsageCollector:
    collector = UsageCollector()

    def call(request, tenant, operation, attempt, model, characters, usage, *, error=None):
        # Only synthetic text is constructed. No payload is retained.
        estimate = estimate_tokens("x" * characters)
        with tracer.start_as_current_span("llm_generation") as span:
            if usage is None:
                usage = TokenUsage("estimated", estimate, estimate_tokens("y" * 80))
            event = UsageEvent(
                request, tenant, model, operation, attempt, usage,
                trace_id=format_trace_id(span.get_span_context().trace_id),
            )
            span.set_attributes({
                "gen_ai.request.model": model,
                "app.operation": operation,
                "app.attempt.id": attempt,
                "app.usage.source": usage.usage_source,
                "app.estimated_input_tokens": estimate,
                "app.execution.mode": event.execution_mode,
            })
            if usage.total_tokens is not None:
                span.set_attributes({
                    "gen_ai.usage.input_tokens": usage.input_tokens,
                    "gen_ai.usage.output_tokens": usage.output_tokens,
                })
            if error:
                span.set_status(StatusCode.ERROR, error)
            collector.record(event)
            return event

    reported = "provider_reported"
    with tracer.start_as_current_span("request", attributes={"app.request.id": "r1"}):
        first = call("r1", "alpha", "rewrite", "a1", "small", 152, TokenUsage(reported, 40, 10))
        collector.record(first)  # Redelivery, no new execution.
        call("r1", "alpha", "answer", "a2", "large", 760,
             TokenUsage(reported, 200, 60, cached_input_tokens=80, reasoning_tokens=15))

    with tracer.start_as_current_span("request", attributes={"app.request.id": "r2"}):
        call("r2", "beta", "extract", "a3", "small", 320, TokenUsage(reported, 80, 10),
             error="Invalid structured output")
        call("r2", "beta", "extract", "a4", "small", 320, TokenUsage(reported, 80, 30))
        call("r2", "beta", "summarize", "a5", "large", 400, None)

    with tracer.start_as_current_span("request", attributes={"app.request.id": "r3"}) as root:
        call("r3", "alpha", "stream", "a6", "large", 640, TokenUsage("unknown"),
             error="Stream interrupted")
        root.set_status(StatusCode.ERROR, "Stream interrupted")
    return collector


def main():
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "token-demo")
    try:
        collector = run_demo(provider.get_tracer("tokens.demo"))
        print(json.dumps({
            "simulation": "All provider-reported counts are simulated. No live calls.",
            "calls": [asdict(event) for event in collector.events.values()],
            "llm_spans": [{"status": span.status.status_code.name, **span.attributes} for span in exporter.get_finished_spans()
                                if span.name == "llm_generation"],
            **collector.report(),
        }, default=str, indent=2))
    finally:
        provider.shutdown()


if __name__ == "__main__":
    main()
