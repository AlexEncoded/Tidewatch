"""Input ports owned by the maintenance application context."""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from ...domain.shared.buoy import BuoySnapshot
from ...domain.shared.device import DeviceHealthSnapshot, DeviceSnapshot
from ...domain.shared.location import LocationTelemetrySnapshot
from ...domain.shared.device import SensorChannel
from ...domain.sensors.acoustic_altimeter import AcousticAltimeterTelemetrySnapshot
from ...domain.sensors.air_temperature import AirTemperatureTelemetrySnapshot
from ...domain.sensors.ambient_light import AmbientLightTelemetrySnapshot
from ...domain.sensors.atmospheric_pressure import AtmosphericPressureTelemetrySnapshot
from ...domain.sensors.battery import BatteryTelemetrySnapshot
from ...domain.sensors.battery_health import BatteryHealthSnapshot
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
from ...domain.sensors.sensor_family import SensorFamily
from ...domain.sensors.sensor_health import SensorHealthCheckSnapshot, SensorHealthSnapshot
from ...domain.sensors.sensor_telemetry import SensorTelemetrySnapshot
from ...domain.sensors.temperature import TemperatureTelemetrySnapshot
from ...domain.sensors.turbidity import TurbidityTelemetrySnapshot
from ...domain.sensors.underwater_acoustic import UnderwaterAcousticTelemetrySnapshot
from ...domain.sensors.wind import WindTelemetrySnapshot


@runtime_checkable
class MaintenanceReader(Protocol):
    """Read the fleet and telemetry needed to evaluate maintenance state."""

    def list_buoy_snapshots(self) -> list[BuoySnapshot]:
        ...

    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def get_device_snapshot(self, device_id: str) -> DeviceSnapshot | None:
        ...

    def mark_device_seen_by_id(
        self, device_id: str, seen_at: datetime
    ) -> DeviceSnapshot | None:
        ...

    def add_battery(self, reading: BatteryTelemetrySnapshot) -> BatteryTelemetrySnapshot:
        ...

    def list_batteries(
        self,
        buoy_id: str,
        limit: int,
        device_id: str | None = None,
        physical_device_id: str | None = None,
    ) -> list[BatteryTelemetrySnapshot]:
        ...

    def latest_battery(
        self,
        buoy_id: str,
        device_id: str | None = None,
        physical_device_id: str | None = None,
    ) -> BatteryTelemetrySnapshot | None:
        ...

    def list_device_snapshots(self, buoy_id: str) -> list[DeviceSnapshot]:
        ...

    def list_locations(
        self,
        buoy_id: str,
        limit: int,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[LocationTelemetrySnapshot]:
        ...

    def list_sensor_health_checks(
        self, buoy_id: str, limit: int
    ) -> list[SensorHealthCheckSnapshot]:
        ...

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


class MaintenanceMetrics(Protocol):
    """Publish operational maintenance values for one buoy evaluation."""

    def record_evaluation(
        self,
        buoy_id: str,
        battery_health: BatteryHealthSnapshot,
        average_speed_mps: float | None,
    ) -> None:
        ...


class MaintenanceSensorHealthResult(Protocol):
    """Sensor-health details used to build maintenance issues."""

    health: SensorHealthSnapshot
    last_valid_readings: Mapping[
        SensorFamily, Mapping[SensorChannel, Sequence[SensorTelemetrySnapshot]]
    ]
    degradation_thresholds: Mapping[str, float]


MaintenanceSensorHealthEvaluator = Callable[
    [MaintenanceReader, str, float, datetime], MaintenanceSensorHealthResult
]


class MaintenanceMovementResult(Protocol):
    """Movement-analysis fields consumed by maintenance rules."""

    average_speed_mps: float | None


MaintenanceMovementEstimator = Callable[
    [MaintenanceReader, str, int], MaintenanceMovementResult
]
MaintenanceDeviceHealthEvaluator = Callable[
    [MaintenanceReader, str, datetime, float], Sequence[DeviceHealthSnapshot]
]

MaintenanceBatteryHealthEvaluator = Callable[
    [
        str,
        BatteryTelemetrySnapshot | None,
        BatteryTelemetrySnapshot | None,
        datetime,
        float,
    ],
    BatteryHealthSnapshot,
]
