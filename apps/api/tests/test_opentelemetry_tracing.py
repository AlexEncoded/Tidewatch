from contextlib import contextmanager
from types import SimpleNamespace

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.adapters.opentelemetry import tracing
from app.workers.maintenance_notification_worker import (
    process_next_maintenance_notification_job,
)


def test_worker_telemetry_is_disabled_by_default(monkeypatch) -> None:
    monkeypatch.delenv("OTEL_ENABLED", raising=False)

    assert tracing.configure_worker_telemetry() is False


def test_worker_telemetry_uses_worker_service_name_and_otlp_endpoint(monkeypatch) -> None:
    captured = {}

    class FakeProvider:
        def __init__(self, resource):
            self.resource = resource

        def add_span_processor(self, processor):
            captured["processor"] = processor

    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.delenv("OTEL_SERVICE_NAME", raising=False)
    monkeypatch.setenv(
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "http://collector:4318/v1/traces"
    )
    monkeypatch.setattr(tracing, "TracerProvider", FakeProvider)
    monkeypatch.setattr(
        tracing, "OTLPSpanExporter", lambda endpoint: ("exporter", endpoint)
    )
    monkeypatch.setattr(
        tracing, "BatchSpanProcessor", lambda exporter: ("processor", exporter)
    )
    monkeypatch.setattr(
        tracing.trace,
        "set_tracer_provider",
        lambda provider: captured.setdefault("provider", provider),
    )

    assert tracing.configure_worker_telemetry() is True
    provider = captured["provider"]
    assert provider.resource.attributes["service.name"] == "tidewatch-worker"
    assert captured["processor"] == (
        "processor",
        ("exporter", "http://collector:4318/v1/traces"),
    )


def test_worker_job_span_records_queue_job_and_attempt(monkeypatch) -> None:
    captured = {}
    parent_context = {"traceparent": "00-11111111111111111111111111111111-2222222222222222-01"}
    extracted = object()

    class FakeSpan:
        def set_attribute(self, name, value):
            captured.setdefault("attributes", {})[name] = value

    class FakeTracer:
        @contextmanager
        def start_as_current_span(self, name, *, context):
            captured["name"] = name
            captured["context"] = context
            yield FakeSpan()

    monkeypatch.setattr(tracing.trace, "get_tracer", lambda _name: FakeTracer())

    def extract(carrier):
        captured["carrier"] = carrier
        return extracted

    monkeypatch.setattr(
        tracing.propagate, "extract", extract
    )

    with tracing.trace_worker_job(
        "telemetry_ingestion", "job-1", 3, parent_context
    ):
        captured["active"] = True

    assert captured["name"] == "tidewatch.telemetry_ingestion.process"
    assert captured["active"] is True
    assert captured["carrier"] == parent_context
    assert captured["context"] is extracted
    assert captured["attributes"] == {
        "tidewatch.queue.name": "telemetry_ingestion",
        "tidewatch.job.id": "job-1",
        "tidewatch.job.attempt": 3,
    }


def test_current_trace_context_injects_trace_headers_but_not_baggage(monkeypatch) -> None:
    def inject(carrier):
        carrier.update(
            traceparent="00-11111111111111111111111111111111-2222222222222222-01",
            tracestate="vendor=value",
            baggage="sensitive=value",
        )

    monkeypatch.setattr(tracing.propagate, "inject", inject)

    assert tracing.current_trace_context() == {
        "traceparent": "00-11111111111111111111111111111111-2222222222222222-01",
        "tracestate": "vendor=value",
    }


def test_worker_job_span_continues_the_request_trace(monkeypatch) -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(tracing.trace, "get_tracer", provider.get_tracer)
    api_tracer = provider.get_tracer("tidewatch.api.test")
    request_span = api_tracer.start_span("http.request")

    with tracing.trace.use_span(request_span, end_on_exit=True):
        parent_context = tracing.current_trace_context()
        assert parent_context is not None
        with tracing.trace_worker_job(
            "telemetry_ingestion", "job-1", 1, parent_context
        ):
            pass

    spans = {span.name: span for span in exporter.get_finished_spans()}
    worker_span = spans["tidewatch.telemetry_ingestion.process"]
    assert worker_span.context.trace_id == request_span.get_span_context().trace_id
    assert worker_span.parent.span_id == request_span.get_span_context().span_id


def test_maintenance_notification_worker_span_continues_the_request_trace(
    monkeypatch,
) -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(tracing.trace, "get_tracer", provider.get_tracer)
    api_tracer = provider.get_tracer("tidewatch.api.test")
    request_span = api_tracer.start_span("http.request")

    class JobRepository:
        def claim_next(self, *_args):
            return self.job

        def complete(self, *_args):
            return self.job

        def fail(self, *_args):
            raise AssertionError("successful delivery must not fail")

    class WebhookResponse:
        def raise_for_status(self):
            return None

    repository = JobRepository()
    with tracing.trace.use_span(request_span, end_on_exit=True):
        trace_context = tracing.current_trace_context()
        assert trace_context is not None
        repository.job = SimpleNamespace(
            job_id="notification-1",
            payload={"source": "tidewatch", "issues": []},
            attempts=1,
            status="processing",
            trace_context=trace_context,
        )
        assert process_next_maintenance_notification_job(
            repository,
            transport=lambda *_args, **_kwargs: WebhookResponse(),
            webhook_url="https://hooks.example.test/tidewatch",
            lease_seconds=30,
            max_attempts=3,
            job_tracer=tracing.trace_worker_job,
        ) is True

    worker_span = next(
        span
        for span in exporter.get_finished_spans()
        if span.name == "tidewatch.maintenance_notification.process"
    )
    assert worker_span.context.trace_id == request_span.get_span_context().trace_id
    assert worker_span.parent.span_id == request_span.get_span_context().span_id
