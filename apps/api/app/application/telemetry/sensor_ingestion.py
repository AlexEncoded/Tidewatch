"""Application use case for sensor readings inside a telemetry batch."""

from collections.abc import Mapping, Sequence
from dataclasses import fields
from typing import Any

from ..shared.sensor_snapshot_factory import SensorTelemetrySnapshotFactory
from ...domain.shared.sensor_family import SensorFamily
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from ...domain.shared.telemetry_family import (
    TELEMETRY_SENSOR_FAMILIES,
    TelemetryInputFamily,
)
from .ports import (
    TelemetryIngestionGateway,
    TelemetryMetrics,
    TelemetrySensorMetricsRecorder,
)


def _sensor_metric_values(reading: SensorTelemetrySnapshot) -> dict[str, float]:
    """Return numeric measurements from a validated sensor snapshot."""
    return {
        item.name: float(value)
        for item in fields(reading)
        if isinstance((value := getattr(reading, item.name)), (int, float))
        and not isinstance(value, bool)
    }


def ingest_sensor_readings(
    buoy_id: str,
    readings: Mapping[TelemetryInputFamily, Sequence[Mapping[str, Any]]],
    batch_device_id: str | None,
    *,
    gateway: TelemetryIngestionGateway,
    snapshot_factory: SensorTelemetrySnapshotFactory,
    metrics: TelemetryMetrics,
    record_sensor_metrics: TelemetrySensorMetricsRecorder,
) -> dict[SensorFamily, int]:
    """Build, persist, and instrument every sensor family in a batch."""
    accepted_by_family: dict[SensorFamily, int] = {
        sensor_family: 0 for _, sensor_family in TELEMETRY_SENSOR_FAMILIES
    }
    for input_family, sensor_family in TELEMETRY_SENSOR_FAMILIES:
        for reading_payload in readings[input_family]:
            reading = snapshot_factory.build(
                sensor_family, buoy_id, reading_payload, batch_device_id
            )
            gateway.add_sensor_reading(sensor_family, reading)
            record_sensor_metrics(
                metrics,
                buoy_id,
                sensor_family,
                reading.sensor_channel,
                reading.quality,
                _sensor_metric_values(reading),
            )
            accepted_by_family[sensor_family] += 1
    return accepted_by_family
