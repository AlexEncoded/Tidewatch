"""Input ports owned by the maintenance application context."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from ...domain.shared.buoy import BuoySnapshot
from ...domain.shared.device import DeviceHealthSnapshot, DeviceSnapshot
from ...domain.shared.location import LocationTelemetrySnapshot
from ...domain.shared.device import SensorChannel
from ...domain.shared.battery import BatteryTelemetrySnapshot
from ...domain.shared.reading_quality import MeasuredReading
from ...domain.shared.sensor_family import SensorFamily
from ...application.shared.buoy_activity_ports import BuoyActivityTracker
from .contracts import (
    MaintenanceBatteryHealth,
    MaintenanceSensorHealth,
)
from ..shared.sensor_telemetry_reader import SensorHealthEvaluationReader


class MaintenanceBuoyStore(BuoyActivityTracker, Protocol):
    """Expose buoy activity and snapshots used by maintenance persistence."""

    def list_buoy_snapshots(self) -> Sequence[BuoySnapshot]:
        ...


class MaintenanceLocationReader(Protocol):
    """Read location history required by maintenance evaluation."""

    def list_locations(
        self,
        buoy_id: str,
        limit: int,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> Sequence[LocationTelemetrySnapshot]:
        ...


class MaintenanceDeviceStore(Protocol):
    """Read and update physical device state for maintenance."""

    def get_device_snapshot(self, device_id: str) -> DeviceSnapshot | None:
        ...

    def mark_device_seen_by_id(
        self, device_id: str, seen_at: datetime
    ) -> DeviceSnapshot | None:
        ...

    def list_device_snapshots(self, buoy_id: str) -> Sequence[DeviceSnapshot]:
        ...


class MaintenanceBatteryStore(Protocol):
    """Read and record battery telemetry required by maintenance."""

    def add_battery(self, reading: BatteryTelemetrySnapshot) -> BatteryTelemetrySnapshot:
        ...

    def list_batteries(
        self,
        buoy_id: str,
        limit: int,
        device_id: str | None = None,
        physical_device_id: str | None = None,
    ) -> Sequence[BatteryTelemetrySnapshot]:
        ...

    def latest_battery(
        self,
        buoy_id: str,
        device_id: str | None = None,
        physical_device_id: str | None = None,
    ) -> BatteryTelemetrySnapshot | None:
        ...


class MaintenanceSensorReader(SensorHealthEvaluationReader, Protocol):
    """Expose the sensor histories maintenance needs from its own port module."""


@runtime_checkable
class MaintenanceReader(SensorHealthEvaluationReader, Protocol):
    """Read the fleet and telemetry needed to evaluate maintenance state."""

    def list_buoy_snapshots(self) -> Sequence[BuoySnapshot]:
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
    ) -> Sequence[BatteryTelemetrySnapshot]:
        ...

    def latest_battery(
        self,
        buoy_id: str,
        device_id: str | None = None,
        physical_device_id: str | None = None,
    ) -> BatteryTelemetrySnapshot | None:
        ...

    def list_device_snapshots(self, buoy_id: str) -> Sequence[DeviceSnapshot]:
        ...

    def list_locations(
        self,
        buoy_id: str,
        limit: int,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> Sequence[LocationTelemetrySnapshot]:
        ...

    # Sensor family reads come from SensorHealthEvaluationReader.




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
    """Minimal sensor-health result needed by maintenance issue evaluation."""

    health: MaintenanceSensorHealth
    degradation_description: str
    latest_readings: Mapping[SensorFamily, Sequence[MeasuredReading]]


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


@dataclass(frozen=True)
class MaintenanceEvaluators:
    """Use-case collaborators composed by the outer application boundary."""

    sensor_health: MaintenanceSensorHealthEvaluator
    battery_health: MaintenanceBatteryHealthEvaluator
    movement: MaintenanceMovementEstimator
    device_health: MaintenanceDeviceHealthEvaluator
