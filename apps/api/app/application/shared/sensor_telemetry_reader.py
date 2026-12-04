"""Shared read port for the telemetry families used by application contexts."""

from typing import Protocol, runtime_checkable

from ...domain.shared.device import SensorChannel
from ...domain.sensors.acoustic_altimeter import AcousticAltimeterTelemetrySnapshot
from ...domain.sensors.air_temperature import AirTemperatureTelemetrySnapshot
from ...domain.sensors.ambient_light import AmbientLightTelemetrySnapshot
from ...domain.sensors.atmospheric_pressure import AtmosphericPressureTelemetrySnapshot
from ...domain.sensors.chlorophyll_a import ChlorophyllATelemetrySnapshot
from ...domain.sensors.conductivity import ConductivityTelemetrySnapshot
from ...domain.sensors.dissolved_oxygen import DissolvedOxygenTelemetrySnapshot
from ...domain.sensors.humidity import HumidityTelemetrySnapshot
from ...domain.sensors.imu import ImuTelemetrySnapshot
from ...domain.sensors.marine_current import MarineCurrentTelemetrySnapshot
from ...domain.sensors.ph import PHTelemetrySnapshot
from ...domain.sensors.pressure import PressureTelemetrySnapshot
from ...domain.sensors.rainfall import RainfallTelemetrySnapshot
from ...domain.sensors.salinity import SalinityTelemetrySnapshot
from ...domain.sensors.temperature import TemperatureTelemetrySnapshot
from ...domain.sensors.turbidity import TurbidityTelemetrySnapshot
from ...domain.sensors.underwater_acoustic import UnderwaterAcousticTelemetrySnapshot
from ...domain.sensors.wind import WindTelemetrySnapshot
from ...domain.sensors.sensor_health import SensorHealthCheckSnapshot


@runtime_checkable
class SensorTelemetryReader(Protocol):
    """Read recent telemetry by sensor family and redundant channel."""

    def list_temperatures(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[TemperatureTelemetrySnapshot]:
        ...

    def list_pressures(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[PressureTelemetrySnapshot]:
        ...

    def list_salinity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[SalinityTelemetrySnapshot]:
        ...

    def list_imu(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[ImuTelemetrySnapshot]:
        ...

    def list_ambient_light(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[AmbientLightTelemetrySnapshot]:
        ...

    def list_wind(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[WindTelemetrySnapshot]:
        ...

    def list_marine_current(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[MarineCurrentTelemetrySnapshot]:
        ...

    def list_turbidity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[TurbidityTelemetrySnapshot]:
        ...

    def list_dissolved_oxygen(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[DissolvedOxygenTelemetrySnapshot]:
        ...

    def list_ph(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[PHTelemetrySnapshot]:
        ...

    def list_conductivity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[ConductivityTelemetrySnapshot]:
        ...

    def list_chlorophyll_a(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[ChlorophyllATelemetrySnapshot]:
        ...

    def list_rainfall(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[RainfallTelemetrySnapshot]:
        ...

    def list_humidity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[HumidityTelemetrySnapshot]:
        ...

    def list_air_temperature(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[AirTemperatureTelemetrySnapshot]:
        ...

    def list_atmospheric_pressure(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[AtmosphericPressureTelemetrySnapshot]:
        ...

    def list_acoustic_altimeter(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[AcousticAltimeterTelemetrySnapshot]:
        ...

    def list_underwater_acoustic(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[UnderwaterAcousticTelemetrySnapshot]:
        ...


@runtime_checkable
class SensorHealthInputReader(SensorTelemetryReader, Protocol):
    """Telemetry and identity inputs required for redundant health evaluation."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def list_sensor_health_checks(
        self, buoy_id: str, limit: int
    ) -> list[SensorHealthCheckSnapshot]:
        ...
