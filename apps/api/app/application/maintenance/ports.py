"""Composite input ports for maintenance use cases."""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from ...domain.sensors.battery_health import BatteryHealthSnapshot
from ...domain.fleet.buoy import BuoySnapshot
from ...domain.fleet.devices import SensorChannel
from ...domain.sensors.sensor_family import SensorFamily
from ...domain.sensors.sensor_health import SensorHealthSnapshot
from ...domain.sensors.sensor_telemetry import SensorTelemetrySnapshot
from ..sensors.battery_ports import BatteryTelemetryReader
from ..fleet.device_ports import DeviceHealthReader
from ..fleet.ports import LocationTelemetryReader
from ..sensors.sensor_health_ports import SensorHealthReader


@runtime_checkable
class MaintenanceReader(
    LocationTelemetryReader,
    BatteryTelemetryReader,
    SensorHealthReader,
    DeviceHealthReader,
    Protocol,
):
    """Read-only queries required by the maintenance application service."""

    def list_buoy_snapshots(self) -> list[BuoySnapshot]:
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


MaintenanceSensorHealthEvaluator = Callable[
    [MaintenanceReader, str, float, datetime], MaintenanceSensorHealthResult
]
