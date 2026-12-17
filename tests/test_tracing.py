from importlib import import_module

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from common.telemetry import create_provider

demo = import_module("concepts.01_llm_tracing.demo")


@pytest.fixture(params=["success", "failure"])
def spans(request, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-secret-canary")
    monkeypatch.setenv("LLM_EXECUTION_MODE", "live")
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "test-rag")
    tracer = provider.get_tracer("test")
    try:
        if request.param == "failure":
            with pytest.raises(demo.GenerationError):
                demo.run_rag(tracer, fail=True)
        else:
            demo.run_rag(tracer)
        finished = exporter.get_finished_spans()
        assert len(finished) == (5 if request.param == "success" else 4)
        yield request.param, {span.name: span for span in finished}
    finally:
        provider.shutdown()


def test_trace_structure_and_attributes(spans):
    scenario, by_name = spans
    root = by_name["rag_request"]
    assert root.parent is None
    assert root.attributes["rag.request.id"]
    assert root.attributes["rag.execution.mode"] == "mock"
    for span in by_name.values():
        assert span.context.trace_id == root.context.trace_id
        if span is not root:
            assert span.parent.span_id == root.context.span_id
        assert span.end_time >= span.start_time

    retrieval = by_name["document_retrieval"].attributes
    assert retrieval["rag.retrieval.strategy"] == "mock_ranked"
    assert retrieval["rag.retrieval.document_count"] == retrieval["rag.retrieval.top_k"] == 2
    context = by_name["context_building"].attributes
    assert context["rag.context.characters"] > 0
    generation = by_name["llm_generation"].attributes
    assert generation["rag.execution.mode"] == "mock"
    assert generation["gen_ai.request.model"] == "mock-rag-v1"
    assert generation["gen_ai.usage.input_tokens"] >= context["rag.context.estimated_tokens"] > 0
    assert generation["gen_ai.usage.output_tokens"] == (8 if scenario == "success" else 0)


def test_outcome_and_exception_ownership(spans):
    scenario, by_name = spans
    errors = {s.name for s in by_name.values() if s.status.status_code == StatusCode.ERROR}
    exceptions = [s.name for s in by_name.values() for e in s.events if e.name == "exception"]
    status = by_name["rag_request"].attributes["rag.request.status"]
    if scenario == "failure":
        assert status == "failed"
        assert errors == {"rag_request", "llm_generation"}
        assert exceptions == ["llm_generation"]
        assert "response_validation" not in by_name
    else:
        assert status == "success"
        assert not errors and not exceptions
        validation = by_name["response_validation"].attributes
        assert validation["rag.validation.status"] == "passed"
        assert validation["rag.validation.citation_count"] == 2


def test_no_sensitive_payloads(spans):
    _, by_name = spans
    for span in by_name.values():
        serialized = span.to_json()
        for forbidden in ("test-secret-canary", "Synthetic passage", "Synthetic answer",
                          "OPENAI_API_KEY", "prompt", "gen_ai.input.messages"):
            assert forbidden not in serialized
