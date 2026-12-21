"""Application use case for durable telemetry batch enqueueing."""

from datetime import datetime, timezone
from typing import cast

from ...domain.shared.device import SensorChannel
from ...domain.shared.reading_quality import ReadingQuality
from ...domain.shared.telemetry_family import TELEMETRY_SENSOR_FAMILIES
from ...domain.telemetry.job import TelemetryIngestionEnqueueResult
from .batch import TelemetryBatchCommand
from .ports import (
    TelemetryIngestionGateway,
    TelemetryIngestionJobStore,
    TelemetryMetrics,
    TelemetrySensorMetricsRecorder,
)


def enqueue_telemetry_batch(
    buoy_id: str,
    payload: TelemetryBatchCommand,
    *,
    gateway: TelemetryIngestionGateway,
    metrics: TelemetryMetrics,
    jobs: TelemetryIngestionJobStore,
    record_sensor_metrics: TelemetrySensorMetricsRecorder,
    clock_observation_at: datetime | None,
    idempotency_key: str | None,
    idempotency_fingerprint: str | None,
    trace_context: dict[str, str] | None,
) -> TelemetryIngestionEnqueueResult:
    """Queue a validated batch and publish metrics only for a new job."""
    if payload.device_id is None:
        seen_at = datetime.now(timezone.utc)
        gateway.mark_buoy_seen_by_id(buoy_id, seen_at)
        metrics.metric("buoy_last_seen_timestamp_seconds").labels(buoy_id=buoy_id).set(
            seen_at.timestamp()
        )
    result = jobs.enqueue_with_result(
        buoy_id,
        payload.as_json_mapping(),
        now=clock_observation_at,
        idempotency_key=idempotency_key,
        idempotency_fingerprint=idempotency_fingerprint,
        trace_context=trace_context,
    )
    if result.created:
        for input_family, sensor_family in TELEMETRY_SENSOR_FAMILIES:
            for reading in payload.readings[input_family]:
                values = {
                    name: value
                    for name, value in reading.items()
                    if isinstance(value, (int, float)) and not isinstance(value, bool)
                }
                record_sensor_metrics(
                    metrics,
                    buoy_id,
                    sensor_family,
                    cast(SensorChannel, reading.get("sensor_channel", "A")),
                    cast(ReadingQuality, reading.get("quality", "good")),
                    values,
                )
    return result
