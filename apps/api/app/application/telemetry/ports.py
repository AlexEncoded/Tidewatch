"""Application ports for telemetry ingestion, queueing, and metrics."""

from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from typing import Protocol, TypeVar, runtime_checkable

from ...domain.fleet.buoy import BuoySnapshot
from ...domain.fleet.devices import DeviceSnapshot, SensorChannel
from ...domain.fleet.location import LocationTelemetrySnapshot
from ...domain.sensors.battery import BatteryTelemetrySnapshot
from ...domain.sensors.reading_quality import ReadingQuality
from ...domain.sensors.sensor_family import SensorFamily
from ...domain.telemetry.job import TelemetryIngestionJobSnapshot
from ..observability.ports import TelemetryMetric, TelemetryMetrics, TelemetryMetricSample
from ..sensors.battery_ports import BatteryTelemetryReader
from ..sensors.ambient_light_ports import AmbientLightTelemetryGateway
from ..sensors.motion_ports import ImuTelemetryGateway
from ..sensors.flow_ports import MarineCurrentTelemetryGateway, WindTelemetryGateway
from ..sensors.marine_water_ports import (
    PressureTelemetryGateway,
    SalinityTelemetryGateway,
    TemperatureTelemetryGateway,
)
from ..sensors.acoustic_sensor_ports import (
    AcousticAltimeterTelemetryGateway,
    UnderwaterAcousticTelemetryGateway,
)
from ..sensors.water_quality_ports import (
    ChlorophyllATelemetryGateway,
    ConductivityTelemetryGateway,
    DissolvedOxygenTelemetryGateway,
    PHTelemetryGateway,
    TurbidityTelemetryGateway,
)
from ..sensors.weather_ports import (
    AirTemperatureTelemetryGateway,
    AtmosphericPressureTelemetryGateway,
    HumidityTelemetryGateway,
    RainfallTelemetryGateway,
)

T = TypeVar("T")


class TelemetryQueueMetricsUnavailable(RuntimeError):
    """Raised when queue metrics cannot be read from their backing store."""


class TelemetryQueueMetricsReader(Protocol):
    """Read bounded-cardinality durable queue metrics for observability."""

    def observability_snapshot(self) -> dict[str, int | float]:
        ...


class TelemetryQueueMetricsPublisher(Protocol):
    """Publish a queue snapshot and the outcome of its collection."""

    def publish_snapshot(self, snapshot: dict[str, int | float]) -> None:
        ...

    def record_collection_failure(self) -> None:
        ...


@runtime_checkable
class TelemetryIngestionJobStore(Protocol):
    """Enqueue and read durable telemetry jobs without SQL coupling."""

    def enqueue(
        self,
        buoy_id: str,
        payload: dict,
        now: datetime | None = None,
        idempotency_key: str | None = None,
        idempotency_fingerprint: str | None = None,
    ) -> TelemetryIngestionJobSnapshot:
        ...

    def get(self, job_id: str) -> TelemetryIngestionJobSnapshot | None:
        ...


@runtime_checkable
class TelemetryIngestionWorkerStore(Protocol):
    """Claim, complete, and retry durable telemetry jobs from a worker."""

    def claim_next(
        self, now: datetime, lease_seconds: int, max_attempts: int = 5
    ) -> TelemetryIngestionJobSnapshot | None:
        ...

    def complete(
        self, job_id: str, attempt: int, now: datetime
    ) -> TelemetryIngestionJobSnapshot | None:
        ...

    def fail(
        self,
        job_id: str,
        attempt: int,
        error_code: str,
        now: datetime,
        max_attempts: int,
        retry_delay_seconds: int,
    ) -> TelemetryIngestionJobSnapshot | None:
        ...


class TelemetryBatchUnitOfWork(Protocol):
    """Run telemetry ingestion and related state changes atomically."""

    def run_atomically(self, action: Callable[[], T]) -> T:
        ...


@runtime_checkable
class TelemetryIngestionGateway(
    TemperatureTelemetryGateway,
    PressureTelemetryGateway,
    SalinityTelemetryGateway,
    ImuTelemetryGateway,
    AmbientLightTelemetryGateway,
    WindTelemetryGateway,
    MarineCurrentTelemetryGateway,
    TurbidityTelemetryGateway,
    DissolvedOxygenTelemetryGateway,
    PHTelemetryGateway,
    ConductivityTelemetryGateway,
    ChlorophyllATelemetryGateway,
    RainfallTelemetryGateway,
    HumidityTelemetryGateway,
    AirTemperatureTelemetryGateway,
    AtmosphericPressureTelemetryGateway,
    AcousticAltimeterTelemetryGateway,
    UnderwaterAcousticTelemetryGateway,
    BatteryTelemetryReader,
    Protocol,
):
    """Write batch telemetry and support heartbeat/movement use cases."""

    def add_location(
        self, reading: LocationTelemetrySnapshot
    ) -> LocationTelemetrySnapshot:
        ...

    def list_locations(
        self,
        buoy_id: str,
        limit: int,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[LocationTelemetrySnapshot]:
        ...

    def get_device_snapshot(self, device_id: str) -> DeviceSnapshot | None:
        ...

    def mark_device_seen_by_id(
        self, device_id: str, seen_at: datetime
    ) -> DeviceSnapshot | None:
        ...

    def mark_buoy_seen_by_id(
        self, buoy_id: str, seen_at: datetime
    ) -> BuoySnapshot | None:
        ...


TelemetryBatteryRecorder = Callable[
    [TelemetryIngestionGateway, BatteryTelemetrySnapshot, datetime | None],
    BatteryTelemetrySnapshot,
]
TelemetryDeviceHeartbeatRecorder = Callable[
    [
        TelemetryIngestionGateway,
        str,
        str,
        datetime | None,
        Iterable[SensorChannel],
    ],
    tuple[DeviceSnapshot, datetime],
]
TelemetrySensorMetricsRecorder = Callable[
    [
        TelemetryMetrics,
        str,
        SensorFamily,
        SensorChannel,
        ReadingQuality,
        Mapping[str, float],
    ],
    None,
]
