"""Application use case for battery readings inside telemetry batches."""

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from ...domain.shared.device import DeviceOwnershipError
from .errors import TelemetryBatchInvalid, TelemetryDeviceNotFound
from ..shared.battery_snapshot import build_battery_snapshot
from .ports import (
    TelemetryBatteryRecorder,
    TelemetryIngestionGateway,
    TelemetryMetrics,
)


def ingest_battery_readings(
    buoy_id: str,
    readings: Sequence[Mapping[str, Any]],
    batch_device_id: str | None,
    seen_at: datetime | None,
    *,
    gateway: TelemetryIngestionGateway,
    metrics: TelemetryMetrics,
    record_battery: TelemetryBatteryRecorder,
) -> int:
    """Persist batch batteries and publish their device and buoy metrics."""
    accepted = 0
    for reading_data in readings:
        battery_data = dict(reading_data)
        if battery_data["physical_device_id"] is None:
            battery_data["physical_device_id"] = batch_device_id
        battery = build_battery_snapshot(buoy_id, battery_data)
        received_at = seen_at or datetime.now(timezone.utc)
        try:
            saved_battery = record_battery(gateway, battery, received_at)
        except DeviceOwnershipError as exc:
            raise TelemetryDeviceNotFound(str(exc)) from None
        except ValueError as exc:
            raise TelemetryBatchInvalid(str(exc)) from None
        metrics.metric("battery_percent").labels(buoy_id=buoy_id).set(
            battery.battery_percent
        )
        metrics.metric("battery_device_percent").labels(
            buoy_id=buoy_id, device_id=battery.device_id
        ).set(battery.battery_percent)
        if saved_battery.physical_device_id is not None and batch_device_id is None:
            metrics.metric("device_last_seen_timestamp_seconds").labels(
                buoy_id=buoy_id,
                device_id=saved_battery.physical_device_id,
                sensor_channel=saved_battery.device_id,
            ).set(received_at.timestamp())
        metrics.metric("buoy_last_seen_timestamp_seconds").labels(
            buoy_id=buoy_id
        ).set(received_at.timestamp())
        accepted += 1
    return accepted
