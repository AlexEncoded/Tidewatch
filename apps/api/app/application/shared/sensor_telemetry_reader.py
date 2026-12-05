"""Shared read port for the telemetry families used by application contexts."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from ...domain.shared.device import SensorChannel
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot


@runtime_checkable
class SensorTelemetryReader(Protocol):
    """Read recent telemetry by sensor family and redundant channel."""

    def list_temperatures(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_pressures(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_salinity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_imu(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_ambient_light(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_wind(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_marine_current(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_turbidity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_dissolved_oxygen(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_ph(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_conductivity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_chlorophyll_a(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_rainfall(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_humidity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_air_temperature(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_atmospheric_pressure(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_acoustic_altimeter(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...

    def list_underwater_acoustic(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[SensorTelemetrySnapshot]:
        ...


@runtime_checkable
class SensorHealthEvaluationReader(SensorTelemetryReader, Protocol):
    """Telemetry and identity inputs required for health evaluation."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...
