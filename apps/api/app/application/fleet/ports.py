"""Application ports for fleet identity, status, and location operations."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol, runtime_checkable

from ...domain.fleet.buoy import (
    BuoyActivitySnapshot,
    BuoyLocationCommand,
    BuoyStatusCommand,
)
from ...domain.shared.buoy import BuoySnapshot
from ...domain.shared.device import SensorChannel
from ...domain.shared.location import LocationTelemetrySnapshot
from ...domain.shared.battery import BatteryTelemetrySnapshot
from ...domain.shared.sensor_family import SensorFamily
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot

BuoySummaryFamily = SensorFamily | Literal["battery"]
BuoySummaryChannel = SensorChannel | Literal["latest"]
BuoySummaryReading = SensorTelemetrySnapshot | BatteryTelemetrySnapshot | None
BuoySummaryReadings = dict[
    BuoySummaryFamily, dict[BuoySummaryChannel, BuoySummaryReading]
]
BuoySummaryTelemetryReader = Callable[
    [str, SensorChannel], SensorTelemetrySnapshot | None
]
BuoySummaryBatteryReader = Callable[
    [str, SensorChannel], BatteryTelemetrySnapshot | None
]


class BuoySummaryBuoyReader(Protocol):
    """List buoy snapshots used to build the fleet overview."""

    def list_buoy_snapshots(self) -> Sequence[BuoySnapshot]:
        ...


@dataclass(frozen=True)
class BuoySummarySnapshot:
    """Application read model joining buoy identity and sensor readings."""

    buoy: BuoySnapshot
    latest_readings: BuoySummaryReadings


class FleetLocationReader(Protocol):
    def list_all_locations(
        self,
        limit: int,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> Sequence[LocationTelemetrySnapshot]:
        ...


class StaleBuoyReader(Protocol):
    def list_buoy_activity(self) -> Sequence[BuoyActivitySnapshot]:
        ...


class BuoyStatusRegistry(Protocol):
    def update_buoy_status(
        self, buoy_id: str, command: BuoyStatusCommand
    ) -> BuoySnapshot | None:
        ...


class BuoyLocationUpdater(Protocol):
    def update_buoy_location(
        self, buoy_id: str, command: BuoyLocationCommand
    ) -> BuoySnapshot | None:
        ...


class BuoyRegistrar(Protocol):
    def register_buoy(self, buoy: BuoySnapshot) -> BuoySnapshot:
        ...


class FleetMetrics(Protocol):
    def record_buoy_heartbeat(
        self, buoy_id: str, last_seen_at: datetime | None
    ) -> None:
        ...

    def record_device_heartbeat(
        self,
        buoy_id: str,
        device_id: str,
        sensor_channel: SensorChannel,
        last_seen_at: datetime | None,
    ) -> None:
        ...

    def record_buoy_movement(self, buoy_id: str, speed_mps: float) -> None:
        ...


class AvailabilityMetrics(Protocol):
    """Restore buoy and device heartbeat series at application startup."""

    def clear(self) -> None:
        ...

    def restore_device_heartbeat(
        self,
        buoy_id: str,
        device_id: str,
        sensor_channel: SensorChannel,
        timestamp_seconds: float,
    ) -> None:
        ...

    def restore_buoy_heartbeat(self, buoy_id: str, timestamp_seconds: float) -> None:
        ...


@runtime_checkable
class BuoySummaryReader(Protocol):
    def list_buoy_summaries(self) -> Sequence[BuoySummarySnapshot]:
        ...


class LocationTelemetryReader(Protocol):
    def list_locations(
        self,
        buoy_id: str,
        limit: int,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> Sequence[LocationTelemetrySnapshot]:
        ...


class BuoyLocationHistoryReader(LocationTelemetryReader, Protocol):
    def buoy_exists(self, buoy_id: str) -> bool:
        ...


class MovementAnalysisReader(LocationTelemetryReader, Protocol):
    """Read buoy locations and identity for fleet movement analysis."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...
