"""Publish physical-device health metrics from a telemetry batch."""

from datetime import datetime, timezone

from ...domain.shared.device import DeviceSnapshot
from .batch import TelemetryBatchCommand
from .ports import TelemetryMetrics


def latest_measurement_time(payload: TelemetryBatchCommand) -> datetime | None:
    """Return the latest timestamp represented in the batch, normalized to UTC."""
    timestamps = [
        reading.get("measured_at")
        for family in payload.readings.values()
        for reading in family
        if isinstance(reading.get("measured_at"), datetime)
    ]
    for data in (
        payload.location,
        payload.device_runtime,
        payload.device_communications,
    ):
        if data is not None and isinstance(data.get("measured_at"), datetime):
            timestamps.append(data["measured_at"])
    if not timestamps:
        return None
    normalized = [
        value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
        for value in timestamps
    ]
    return max(normalized, key=lambda value: value.timestamp())


def record_device_health_metrics(
    metrics: TelemetryMetrics,
    buoy_id: str,
    device: DeviceSnapshot,
    seen_at: datetime,
    payload: TelemetryBatchCommand,
    clock_observation_at: datetime | None,
) -> None:
    """Record heartbeat, clock, runtime, and communication metrics for a device."""
    metrics.metric("device_last_seen_timestamp_seconds").labels(
        buoy_id=buoy_id,
        device_id=device.device_id,
        sensor_channel=device.sensor_channel,
    ).set(seen_at.timestamp())
    metrics.metric("buoy_last_seen_timestamp_seconds").labels(buoy_id=buoy_id).set(
        seen_at.timestamp()
    )
    if clock_observation_at is not None:
        latest_measurement = latest_measurement_time(payload)
        if latest_measurement is not None:
            metrics.metric("device_clock_offset_seconds").labels(
                buoy_id=buoy_id,
                device_id=device.device_id,
                sensor_channel=device.sensor_channel,
            ).set((latest_measurement - clock_observation_at).total_seconds())

    runtime_labels = {
        "buoy_id": buoy_id,
        "device_id": device.device_id,
        "sensor_channel": device.sensor_channel,
    }
    if payload.device_runtime is not None:
        metrics.metric("device_cpu_usage_percent").labels(
            **runtime_labels
        ).set(payload.device_runtime["cpu_usage_percent"])
        metrics.metric("device_memory_usage_percent").labels(
            **runtime_labels
        ).set(payload.device_runtime["memory_usage_percent"])
    if payload.device_communications is not None:
        communications = payload.device_communications
        for field, metric_name in (
            ("packet_loss_percent", "device_packet_loss_percent"),
            ("round_trip_latency_ms", "device_round_trip_latency_ms"),
            ("signal_strength_dbm", "device_signal_strength_dbm"),
            ("signal_to_noise_ratio_db", "device_signal_to_noise_ratio_db"),
        ):
            value = communications[field]
            if value is not None:
                metrics.metric(metric_name).labels(**runtime_labels).set(value)
