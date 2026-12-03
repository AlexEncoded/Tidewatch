"""Composite input ports for cross-context analysis use cases."""

from datetime import datetime
from typing import Protocol

from ...domain.analytics.wave import WaveAnalysisSnapshot
from ...domain.shared.location import LocationTelemetrySnapshot
from ...domain.shared.device import SensorChannel
from ...domain.sensors.imu import ImuTelemetrySnapshot
from ...domain.sensors.pressure import PressureTelemetrySnapshot
from ...domain.sensors.temperature import TemperatureTelemetrySnapshot


class PressureAnalysisReader(Protocol):
    """Read pressure telemetry required by sea-state analysis."""

    def list_pressures(
        self,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> list[PressureTelemetrySnapshot]:
        ...

    def buoy_exists(self, buoy_id: str) -> bool:
        ...


class TemperatureAnalysisReader(Protocol):
    """Read temperature telemetry required by temperature analysis."""

    def list_temperatures(
        self,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> list[TemperatureTelemetrySnapshot]:
        ...

    def buoy_exists(self, buoy_id: str) -> bool:
        ...


class LocationAnalysisReader(Protocol):
    """Read location snapshots required by analytics use cases."""

    def list_locations(
        self,
        buoy_id: str,
        limit: int,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[LocationTelemetrySnapshot]:
        ...


class WaveAnalysisReader(LocationAnalysisReader, Protocol):
    """Compose sensor and fleet reads required by wave analysis."""

    def list_imu(
        self,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> list[ImuTelemetrySnapshot]:
        ...

    def buoy_exists(self, buoy_id: str) -> bool:
        ...


class WaveAnalysisMetrics(Protocol):
    """Publish a completed wave-analysis result to operational metrics."""

    def record_analysis(self, result: WaveAnalysisSnapshot) -> None:
        ...
