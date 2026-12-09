"""Port for creating validated sensor snapshots from telemetry payloads."""

from collections.abc import Mapping
from typing import Protocol

from ...domain.shared.sensor_family import SensorFamily
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot


class SensorTelemetrySnapshotFactory(Protocol):
    """Create a family-specific validated snapshot for batch ingestion."""

    def build(
        self,
        family: SensorFamily,
        buoy_id: str,
        reading_data: Mapping[str, object],
        batch_device_id: str | None,
    ) -> SensorTelemetrySnapshot:
        ...
