"""Application use case for validating a device attached to a batch."""

from datetime import datetime

from ...domain.shared.device import DeviceOwnershipError
from .batch import TelemetryBatchCommand
from .device_health_metrics import record_device_health_metrics
from .errors import TelemetryBatchInvalid, TelemetryDeviceNotFound
from .ports import (
    TelemetryDeviceHeartbeatRecorder,
    TelemetryIngestionGateway,
    TelemetryMetrics,
)


def register_batch_device(
    buoy_id: str,
    payload: TelemetryBatchCommand,
    *,
    gateway: TelemetryIngestionGateway,
    metrics: TelemetryMetrics,
    record_heartbeat: TelemetryDeviceHeartbeatRecorder,
    clock_observation_at: datetime | None,
) -> datetime | None:
    """Validate device ownership and channel assignments, then record health."""
    if payload.device_id is None:
        return None

    sensor_channels = tuple(
        reading["sensor_channel"]
        for family_name, family in payload.readings.items()
        if family_name != "battery"
        for reading in family
    ) + tuple(
        reading["device_id"] for reading in payload.readings["battery"]
    )
    try:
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
    return seen_at
