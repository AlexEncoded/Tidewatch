"""Shared storage port for typed sensor-family telemetry."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from ...domain.shared.device import SensorChannel
from ...domain.shared.reading_quality import ReadingQuality
from ...domain.shared.sensor_family import SensorFamily
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot


class SensorTelemetryStore(Protocol):
    """Store and read sensor-family snapshots without adapter coupling."""

    def add_sensor_reading(
        self, family: SensorFamily, reading: SensorTelemetrySnapshot
    ) -> SensorTelemetrySnapshot:
        ...

    def list_sensor_readings(
        self,
        family: SensorFamily,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...


class SensorQualityCountsReader(Protocol):
    """Aggregate quality labels across sensor-family telemetry storage."""

    def quality_counts(self, buoy_id: str) -> Mapping[ReadingQuality, int]:
        ...
