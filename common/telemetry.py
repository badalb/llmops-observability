"""Local tracing without changing the process-wide provider."""

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter


def create_provider(exporter: SpanExporter, service_name: str) -> TracerProvider:
    provider = TracerProvider(
        resource=Resource({"service.name": service_name}), shutdown_on_exit=False
    )
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider
