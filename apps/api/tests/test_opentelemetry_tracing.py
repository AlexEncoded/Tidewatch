from contextlib import contextmanager

from app.adapters.opentelemetry import tracing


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

    class FakeSpan:
        def set_attribute(self, name, value):
            captured.setdefault("attributes", {})[name] = value

    class FakeTracer:
        @contextmanager
        def start_as_current_span(self, name):
            captured["name"] = name
            yield FakeSpan()

    monkeypatch.setattr(tracing.trace, "get_tracer", lambda _name: FakeTracer())

    with tracing.trace_worker_job("telemetry_ingestion", "job-1", 3):
        captured["active"] = True

    assert captured["name"] == "tidewatch.telemetry_ingestion.process"
    assert captured["active"] is True
    assert captured["attributes"] == {
        "tidewatch.queue.name": "telemetry_ingestion",
        "tidewatch.job.id": "job-1",
        "tidewatch.job.attempt": 3,
    }
