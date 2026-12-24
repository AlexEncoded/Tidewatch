"""Shared construction helpers for validated battery telemetry."""

from collections.abc import Mapping
from typing import Any

from ...domain.shared.battery import BatteryTelemetrySnapshot


def build_battery_snapshot(
    buoy_id: str,
    reading_data: Mapping[str, Any],
) -> BatteryTelemetrySnapshot:
    """Normalize a validated battery payload into a domain snapshot."""
    return BatteryTelemetrySnapshot(buoy_id=buoy_id, **dict(reading_data))
