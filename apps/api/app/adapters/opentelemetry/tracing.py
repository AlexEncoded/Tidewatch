"""Optional OpenTelemetry tracing configuration for API and worker processes."""

from collections.abc import Iterator
from contextlib import contextmanager
import os

from fastapi import FastAPI
from opentelemetry import propagate, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def _configure_provider(default_service_name: str) -> bool:
    """Configure an OTLP provider when tracing is explicitly enabled."""
    if os.getenv("OTEL_ENABLED", "false").lower() not in {"1", "true", "yes"}:
        return False

    resource = Resource.create(
        {"service.name": os.getenv("OTEL_SERVICE_NAME", default_service_name)}
    )
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(
        endpoint=os.getenv(
            "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
            "http://localhost:4318/v1/traces",
        )
    )
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return True


def configure_telemetry(app: FastAPI) -> bool:
    """Enable OTLP tracing for the API only when explicitly requested."""
    if not _configure_provider("tidewatch-api"):
        return False

    FastAPIInstrumentor.instrument_app(app, excluded_urls="/metrics")
    return True


def configure_worker_telemetry() -> bool:
    """Enable OTLP tracing for background queue workers."""
    return _configure_provider("tidewatch-worker")


def current_trace_context() -> dict[str, str] | None:
    """Return W3C trace headers for durable propagation, excluding baggage."""
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    trace_headers = {
        key: carrier[key]
        for key in ("traceparent", "tracestate")
        if key in carrier
    }
    return trace_headers or None


@contextmanager
def trace_worker_job(
    queue_name: str,
    job_id: str,
    attempt: int,
    parent_context: dict[str, str] | None = None,
) -> Iterator[None]:
    """Create a span around one claimed durable worker job."""
    tracer = trace.get_tracer("tidewatch.worker")
    context = propagate.extract(parent_context or {})
    with tracer.start_as_current_span(
        f"tidewatch.{queue_name}.process", context=context
    ) as span:
        span.set_attribute("tidewatch.queue.name", queue_name)
        span.set_attribute("tidewatch.job.id", job_id)
        span.set_attribute("tidewatch.job.attempt", attempt)
        yield
