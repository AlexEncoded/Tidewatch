"""Input ports owned by the maintenance application context."""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from ...domain.shared.buoy import BuoySnapshot
from ...domain.shared.device import DeviceHealthSnapshot, DeviceSnapshot
from ...domain.shared.location import LocationTelemetrySnapshot
from ...domain.shared.device import SensorChannel
from ...domain.sensors.battery import BatteryTelemetrySnapshot
from ...domain.sensors.pressure import PressureTelemetrySnapshot
from ...domain.sensors.salinity import SalinityTelemetrySnapshot
from ...domain.shared.sensor_family import SensorFamily
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from ...domain.sensors.temperature import TemperatureTelemetrySnapshot
from .contracts import MaintenanceBatteryHealth, MaintenanceSensorHealth
from ..shared.sensor_telemetry_reader import SensorHealthEvaluationReader


@runtime_checkable
class MaintenanceReader(SensorHealthEvaluationReader, Protocol):
    """Read the fleet and telemetry needed to evaluate maintenance state."""

    def list_buoy_snapshots(self) -> list[BuoySnapshot]:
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




class MaintenanceMetrics(Protocol):
    """Publish operational maintenance values for one buoy evaluation."""

    def record_evaluation(
        self,
        buoy_id: str,
        battery_health: MaintenanceBatteryHealth,
        average_speed_mps: float | None,
    ) -> None:
        ...


class MaintenanceSensorHealthResult(Protocol):
    """Sensor-health details used to build maintenance issues."""

    health: MaintenanceSensorHealth
    last_valid_readings: Mapping[
        SensorFamily, Mapping[SensorChannel, Sequence[SensorTelemetrySnapshot]]
    ]
    degradation_thresholds: Mapping[str, float]


MaintenanceSensorHealthEvaluator = Callable[
    [SensorHealthEvaluationReader, str, float, datetime], MaintenanceSensorHealthResult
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
    MaintenanceBatteryHealth,
]
