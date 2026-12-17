"""Run from the repository root with python -m concepts.01_llm_tracing.demo."""

import argparse
import json
import time
from uuid import uuid4

from opentelemetry.context import Context
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import ConsoleSpanExporter
from opentelemetry.trace import StatusCode, Tracer, format_span_id, format_trace_id

from common.telemetry import create_provider


class GenerationError(Exception):
    """Controlled failure with a fixed, safe message."""


def run_rag(tracer: Tracer, *, fail: bool = False) -> None:
    request = {"rag.request.id": str(uuid4()), "rag.execution.mode": "mock"}
    with tracer.start_as_current_span(
        "rag_request", context=Context(), attributes=request, record_exception=False
    ) as root:
        with tracer.start_as_current_span("document_retrieval") as span:
            time.sleep(0.010)
            documents = ("Synthetic passage A", "Synthetic passage B", "Synthetic passage C")
            top_k = 2
            selected = documents[:top_k]
            span.set_attributes({
                "rag.retrieval.strategy": "mock_ranked",
                "rag.retrieval.top_k": top_k,
                "rag.retrieval.document_count": len(selected),
            })

        with tracer.start_as_current_span("context_building") as span:
            time.sleep(0.005)
            context = "\n".join(selected)
            estimate = (len(context) + 3) // 4
            span.set_attributes({
                "rag.context.characters": len(context),
                "rag.context.estimated_tokens": estimate,
            })

        try:
            with tracer.start_as_current_span("llm_generation") as span:
                span.set_attributes({
                    "gen_ai.request.model": "mock-rag-v1",
                    "gen_ai.usage.input_tokens": estimate + 12,
                    "gen_ai.usage.output_tokens": 0,
                    "rag.execution.mode": "mock",
                })
                time.sleep(0.030)
                if fail:
                    raise GenerationError("Simulated generation failure")
                response = "Synthetic answer [1] [2]"
                span.set_attribute("gen_ai.usage.output_tokens", 8)
        except GenerationError:
            root.set_attribute("rag.request.status", "failed")
            raise

        with tracer.start_as_current_span("response_validation") as span:
            time.sleep(0.005)
            citations = response.count("[")
            span.set_attributes({
                "rag.validation.status": "passed" if citations else "failed",
                "rag.validation.citation_count": citations,
            })
        root.set_attribute("rag.request.status", "success")


def span_record(span: ReadableSpan) -> dict:
    return {
        "trace_id": format_trace_id(span.context.trace_id),
        "name": span.name,
        "span_id": format_span_id(span.context.span_id),
        "parent_span_id": format_span_id(span.parent.span_id) if span.parent else None,
        "duration_ms": round((span.end_time - span.start_time) / 1_000_000, 3),
        "status": span.status.status_code.name,
        "attributes": dict(span.attributes),
        "events": [event.name for event in span.events],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Trace a simulated RAG request.")
    parser.add_argument("--scenario", choices=("success", "failure"), default="success")
    args = parser.parse_args()
    durations = {}

    def render(span: ReadableSpan) -> str:
        record = span_record(span)
        durations[span.name] = record["duration_ms"]
        return json.dumps(record, indent=2) + ("" if span.parent is None else ",\n")

    provider = create_provider(ConsoleSpanExporter(formatter=render), "rag-demo")
    print('{"simulation": "All token counts and timings are simulated", "spans": [')
    try:
        run_rag(provider.get_tracer("rag.demo"), fail=args.scenario == "failure")
        outcome = "success"
    except GenerationError:
        outcome = "failed"
    finally:
        provider.shutdown()

    summary = {
        "outcome": outcome,
        "total_ms": durations.pop("rag_request"),
        "components_ms": durations,
    }
    print('], "summary": ' + json.dumps(summary, indent=2) + "}")


if __name__ == "__main__":
    main()
