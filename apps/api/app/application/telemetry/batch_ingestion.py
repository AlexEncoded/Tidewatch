"""Transport-independent orchestration for telemetry batch ingestion."""

from dataclasses import dataclass, fields
from datetime import datetime, timezone
from typing import cast

from .batch import TelemetryBatchCommand
from .ports import (
    TelemetryBatchUnitOfWork,
    TelemetryBatteryRecorder,
    TelemetryDeviceHeartbeatRecorder,
    TelemetryIngestionJobStore,
    TelemetryMetrics,
    TelemetryMovementMetricsRecorder,
    TelemetrySensorMetricsRecorder,
)
from .ports import TelemetryIngestionGateway
from .ingestion import (
    atomic_telemetry_batch,
    build_location_snapshot,
    build_battery_snapshot,
    empty_accepted_reading_counts,
)
from .device_health_metrics import record_device_health_metrics
from ..shared.sensor_snapshot_factory import SensorTelemetrySnapshotFactory
from ...domain.shared.device import SensorChannel
from ...domain.shared.reading_quality import ReadingQuality
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from ...domain.shared.telemetry_family import (
    TELEMETRY_SENSOR_FAMILIES,
    TelemetryResultFamily,
)
from ...domain.telemetry.job import TelemetryJobIdempotencyConflict, TelemetryJobStatus
from ...domain.shared.device import DeviceOwnershipError


class TelemetryBuoyNotFound(LookupError):
    """Raised when a telemetry batch references an unknown buoy."""


class TelemetryDeviceNotFound(LookupError):
    """Raised when a batch references an unknown or foreign device."""


class TelemetryBatchInvalid(ValueError):
    """Raised when a telemetry batch violates a device or sensor rule."""


class TelemetryIdempotencyConflict(ValueError):
    """Raised when an idempotency key is reused with a different payload."""


@dataclass(frozen=True)
class TelemetryIngestOutcome:
    buoy_id: str
    accepted_readings: int
    accepted_by_family: dict[TelemetryResultFamily, int]


@dataclass(frozen=True)
class TelemetryQueuedOutcome:
    job_id: str
    status: TelemetryJobStatus
    status_url: str


def _sensor_metric_values(reading: SensorTelemetrySnapshot) -> dict[str, float]:
    """Return numeric measurements from a validated sensor snapshot."""
    return {
        item.name: float(value)
        for item in fields(reading)
        if isinstance((value := getattr(reading, item.name)), (int, float))
        and not isinstance(value, bool)
    }


@atomic_telemetry_batch
def process_telemetry_batch(
    buoy_id: str,
    payload: TelemetryBatchCommand,
    *,
    gateway: TelemetryIngestionGateway,
    snapshot_factory: SensorTelemetrySnapshotFactory,
    unit_of_work: TelemetryBatchUnitOfWork,
    metrics: TelemetryMetrics,
    record_battery: TelemetryBatteryRecorder,
    record_heartbeat: TelemetryDeviceHeartbeatRecorder,
    record_sensor_metrics: TelemetrySensorMetricsRecorder,
    record_movement: TelemetryMovementMetricsRecorder,
    jobs: TelemetryIngestionJobStore | None = None,
    idempotency_key: str | None = None,
    queued_mode: bool = False,
    clock_observation_at: datetime | None = None,
    idempotency_fingerprint: str | None = None,
    trace_context: dict[str, str] | None = None,
) -> TelemetryIngestOutcome | TelemetryQueuedOutcome:
    if not gateway.buoy_exists(buoy_id):
        raise TelemetryBuoyNotFound("Buoy not found")
    if payload.device_id is not None:
        try:
            sensor_channels = (
                reading["sensor_channel"]
                for family_name, family in payload.readings.items()
                if family_name != "battery"
                for reading in family
            )
            sensor_channels = (
                *sensor_channels,
                *(reading["device_id"] for reading in payload.readings["battery"]),
            )
            device, seen_at = record_heartbeat(
                gateway,
                buoy_id,
                payload.device_id,
                seen_at=clock_observation_at,
                sensor_channels=sensor_channels,
            )
        except DeviceOwnershipError as exc:
            raise TelemetryDeviceNotFound(str(exc)) from None
        except ValueError as exc:
            raise TelemetryBatchInvalid(str(exc)) from None
        record_device_health_metrics(
            metrics,
            buoy_id,
            device,
            seen_at,
            payload,
            clock_observation_at,
        )
    else:
        seen_at = None

    if queued_mode and jobs is not None:
        if payload.device_id is None:
            seen_at = datetime.now(timezone.utc)
            gateway.mark_buoy_seen_by_id(buoy_id, seen_at)
            metrics.metric("buoy_last_seen_timestamp_seconds").labels(buoy_id=buoy_id).set(
                seen_at.timestamp()
            )
        try:
            enqueue_result = jobs.enqueue_with_result(
                buoy_id,
                payload.as_json_mapping(),
                now=clock_observation_at,
                idempotency_key=idempotency_key,
                idempotency_fingerprint=idempotency_fingerprint,
                trace_context=trace_context,
            )
        except TelemetryJobIdempotencyConflict as exc:
            raise TelemetryIdempotencyConflict(str(exc)) from exc
        if enqueue_result.created:
            for input_family, sensor_family in TELEMETRY_SENSOR_FAMILIES:
                for reading in payload.readings[input_family]:
                    values = {
                        name: value
                        for name, value in reading.items()
                        if isinstance(value, (int, float)) and not isinstance(value, bool)
                    }
                    record_sensor_metrics(
                        metrics,
                        buoy_id,
                        sensor_family,
                        cast(SensorChannel, reading.get("sensor_channel", "A")),
                        cast(ReadingQuality, reading.get("quality", "good")),
                        values,
                    )
        job = enqueue_result.job
        status_url = f"/api/v1/telemetry/jobs/{job.job_id}"
        return TelemetryQueuedOutcome(
            job_id=job.job_id, status=job.status, status_url=status_url
        )

    if payload.location is not None:
        location = build_location_snapshot(
            buoy_id, dict(payload.location), payload.device_id
        )
        gateway.add_location(location)
        if location.altitude_meters is not None:
            metrics.metric("current_gnss_altitude_meters").labels(
                buoy_id=buoy_id
            ).set(location.altitude_meters)
        if location.speed_mps is not None:
            metrics.metric("current_gnss_speed_mps").labels(
                buoy_id=buoy_id
            ).set(location.speed_mps)
        for axis in ("east", "north", "up"):
            velocity = getattr(location, f"velocity_{axis}_mps")
            if velocity is not None:
                metrics.metric(f"current_gnss_velocity_{axis}_mps").labels(
                    buoy_id=buoy_id
                ).set(velocity)
        if location.hdop is not None:
            metrics.metric("current_gnss_hdop").labels(
                buoy_id=buoy_id
            ).set(location.hdop)
        if location.satellites is not None:
            metrics.metric("current_gnss_satellites").labels(
                buoy_id=buoy_id
            ).set(location.satellites)
        record_movement(gateway, metrics, buoy_id)

    accepted = 0
    accepted_by_family = empty_accepted_reading_counts()
    for input_family, sensor_family in TELEMETRY_SENSOR_FAMILIES:
        for reading_payload in payload.readings[input_family]:
            reading = snapshot_factory.build(
                sensor_family, buoy_id, reading_payload, payload.device_id
            )
            gateway.add_sensor_reading(sensor_family, reading)
            record_sensor_metrics(
                metrics,
                buoy_id,
                sensor_family,
                reading.sensor_channel,
                reading.quality,
                _sensor_metric_values(reading),
            )
            accepted_by_family[sensor_family] += 1
            accepted += 1

    for battery_payload in payload.readings["battery"]:
        battery_data = dict(battery_payload)
        if battery_data["physical_device_id"] is None:
            battery_data["physical_device_id"] = payload.device_id
        battery = build_battery_snapshot(buoy_id, battery_data)
        battery_received_at = seen_at or datetime.now(timezone.utc)
        try:
            saved_battery = record_battery(
                gateway, battery, battery_received_at
            )
        except DeviceOwnershipError as exc:
            raise TelemetryDeviceNotFound(str(exc)) from None
        except ValueError as exc:
            raise TelemetryBatchInvalid(str(exc)) from None
        metrics.metric("battery_percent").labels(buoy_id=buoy_id).set(battery.battery_percent)
        metrics.metric("battery_device_percent").labels(
            buoy_id=buoy_id, device_id=battery.device_id
        ).set(battery.battery_percent)
        if saved_battery.physical_device_id is not None and payload.device_id is None:
            metrics.metric("device_last_seen_timestamp_seconds").labels(
                buoy_id=buoy_id,
                device_id=saved_battery.physical_device_id,
                sensor_channel=saved_battery.device_id,
            ).set(battery_received_at.timestamp())
        metrics.metric("buoy_last_seen_timestamp_seconds").labels(buoy_id=buoy_id).set(
            battery_received_at.timestamp()
        )
        accepted_by_family["battery"] += 1
        accepted += 1

    if payload.device_id is None and accepted:
        buoy_seen_at = clock_observation_at or datetime.now(timezone.utc)
        metrics.metric("buoy_last_seen_timestamp_seconds").labels(buoy_id=buoy_id).set(
            buoy_seen_at.timestamp()
        )

    return TelemetryIngestOutcome(
        buoy_id=buoy_id,
        accepted_readings=accepted,
        accepted_by_family=accepted_by_family,
    )
