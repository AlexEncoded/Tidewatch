"""Composite input ports for cross-context analysis use cases."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from ...domain.analytics.wave import WaveAnalysisSnapshot
from ...domain.shared.reading_quality import ReadingQuality
from ...domain.shared.location import LocationTelemetrySnapshot
from ...domain.shared.device import SensorChannel


class BatteryAnalysisReading(Protocol):
    """Battery fields required by discharge analysis."""

    battery_percent: float
    measured_at: datetime


class BatteryAnalysisReader(Protocol):
    """Read battery telemetry needed for historical discharge analysis."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def list_batteries(
        self,
        buoy_id: str,
        limit: int,
        device_id: str | None = None,
    ) -> Sequence[BatteryAnalysisReading]:
        ...


class PressureAnalysisReading(Protocol):
    """Pressure fields required by historical analysis."""

    pressure_kpa: float
    quality: ReadingQuality


class TemperatureAnalysisReading(Protocol):
    """Temperature fields required by historical analysis."""

    temperature_celsius: float
    quality: ReadingQuality


class ImuWaveReading(Protocol):
    """IMU fields required by wave analysis."""

    acceleration_z_mps2: float
    measured_at: datetime
    quality: ReadingQuality


class ImuWaveTelemetryReader(Protocol):
    """Read IMU samples required by wave analysis."""

    def list_imu(
        self,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> Sequence[ImuWaveReading]:
        ...


class PressureAnalysisReader(Protocol):
    """Read pressure telemetry required by sea-state analysis."""

    def list_pressures(
        self,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> Sequence[PressureAnalysisReading]:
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
    ) -> Sequence[TemperatureAnalysisReading]:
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
    ) -> Sequence[LocationTelemetrySnapshot]:
        ...


class WaveAnalysisReader(LocationAnalysisReader, Protocol):
    """Compose sensor and fleet reads required by wave analysis."""

    def list_imu(
        self,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> Sequence[ImuWaveReading]:
        ...

    def buoy_exists(self, buoy_id: str) -> bool:
        ...


class WaveAnalysisMetrics(Protocol):
    """Publish a completed wave-analysis result to operational metrics."""

    def record_analysis(self, result: WaveAnalysisSnapshot) -> None:
        ...
