"""Application ports for telemetry ingestion, queueing, and metrics."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, TypeVar, runtime_checkable

from ...domain.shared.buoy import BuoySnapshot
from ...domain.shared.device import DeviceSnapshot
from ...domain.shared.location import LocationTelemetrySnapshot
from ...domain.shared.device import SensorChannel
from ...domain.shared.battery import BatteryTelemetrySnapshot
from ...domain.shared.reading_quality import ReadingQuality
from ...domain.shared.sensor_family import SensorFamily
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from ...domain.telemetry.job import (
    TelemetryIngestionEnqueueResult,
    TelemetryIngestionJobSnapshot,
)
from ..shared.metrics import TelemetryMetric, TelemetryMetrics, TelemetryMetricSample
from ..shared.sensor_snapshot_factory import SensorTelemetrySnapshotFactory

T = TypeVar("T")


class TelemetryLocationStore(Protocol):
    """Persist and read locations used during telemetry ingestion."""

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
    ) -> Sequence[LocationTelemetrySnapshot]:
        ...


class TelemetryBatteryStore(Protocol):
    """Expose battery and device persistence required by ingestion."""

    def add_battery(
        self, reading: BatteryTelemetrySnapshot
    ) -> BatteryTelemetrySnapshot:
        ...

    def get_device_snapshot(self, device_id: str) -> DeviceSnapshot | None:
        ...

    def get_device_snapshot_for_buoy(
        self, buoy_id: str, device_id: str
    ) -> DeviceSnapshot | None:
        ...

    def mark_device_seen_by_id(
        self, device_id: str, seen_at: datetime
    ) -> DeviceSnapshot | None:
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
        trace_context: dict[str, str] | None = None,
    ) -> TelemetryIngestionJobSnapshot:
        ...

    def enqueue_with_result(
        self,
        buoy_id: str,
        payload: dict,
        now: datetime | None = None,
        idempotency_key: str | None = None,
        idempotency_fingerprint: str | None = None,
        trace_context: dict[str, str] | None = None,
    ) -> TelemetryIngestionEnqueueResult:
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
class TelemetryIngestionGateway(Protocol):
    """Read and write only the records required by batch ingestion."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...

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
    ) -> Sequence[LocationTelemetrySnapshot]:
        ...

    def add_sensor_reading(
        self, family: SensorFamily, reading: SensorTelemetrySnapshot
    ) -> SensorTelemetrySnapshot:
        ...

    def add_battery(
        self, reading: BatteryTelemetrySnapshot
    ) -> BatteryTelemetrySnapshot:
        ...

    def get_device_snapshot(self, device_id: str) -> DeviceSnapshot | None:
        ...

    def get_device_snapshot_for_buoy(
        self, buoy_id: str, device_id: str
    ) -> DeviceSnapshot | None:
        ...

    def mark_device_seen_by_id(
        self, device_id: str, seen_at: datetime
    ) -> DeviceSnapshot | None:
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
TelemetryMovementMetricsRecorder = Callable[
    [TelemetryIngestionGateway, TelemetryMetrics, str], None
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


@dataclass(frozen=True)
class TelemetryBatchCollaborators:
    """Cross-context use cases assembled for telemetry batch processing."""

    snapshot_factory: SensorTelemetrySnapshotFactory
    record_battery: TelemetryBatteryRecorder
    record_heartbeat: TelemetryDeviceHeartbeatRecorder
    record_sensor_metrics: TelemetrySensorMetricsRecorder
    record_movement: TelemetryMovementMetricsRecorder
