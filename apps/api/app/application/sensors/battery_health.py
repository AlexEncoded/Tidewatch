"""Application service for redundant battery health."""

from datetime import datetime, timezone

from ...domain.sensors.battery import BatteryTelemetrySnapshot
from ...domain.sensors.battery_health import (
    BatteryHealthSnapshot,
    estimate_battery_health,
)
from .battery_ports import BatteryMetrics, BatteryTelemetryReader


def build_battery_health_snapshot(
    buoy_id: str,
    device_a: BatteryTelemetrySnapshot | None,
    device_b: BatteryTelemetrySnapshot | None,
    checked_at: datetime,
    threshold: float,
) -> BatteryHealthSnapshot:
    """Build a validated battery-health projection from existing readings."""
    estimate = estimate_battery_health(
        device_a.battery_percent if device_a else None,
        device_b.battery_percent if device_b else None,
        threshold,
    )
    return BatteryHealthSnapshot(
        buoy_id=buoy_id,
        status=estimate.status,
        device_a_percent=estimate.device_a_percent,
        device_b_percent=estimate.device_b_percent,
        delta_percent=estimate.delta_percent,
        degraded_devices=estimate.degraded_devices,
        checked_at=checked_at,
    )


def analyze_battery_health_for_buoy(
    reader: BatteryTelemetryReader,
    buoy_id: str,
    threshold: float,
) -> BatteryHealthSnapshot:
    """Evaluate both battery devices through the persistence port."""
    readings = {
        device_id: reader.latest_battery(buoy_id, device_id)
        for device_id in ("A", "B")
    }
    return build_battery_health_snapshot(
        buoy_id, readings["A"], readings["B"], datetime.now(timezone.utc), threshold
    )


def evaluate_battery_health_for_buoy(
    reader: BatteryTelemetryReader,
    metrics: BatteryMetrics,
    buoy_id: str,
    threshold: float,
) -> BatteryHealthSnapshot | None:
    """Validate, evaluate, and publish a buoy's redundant battery health."""
    if not reader.buoy_exists(buoy_id):
        return None

    result = analyze_battery_health_for_buoy(reader, buoy_id, threshold)
    metrics.record_health(
        buoy_id,
        result.device_a_percent,
        result.device_b_percent,
        result.delta_percent,
    )
    return result
