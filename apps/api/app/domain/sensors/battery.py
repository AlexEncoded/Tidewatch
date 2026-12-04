"""Domain model for battery telemetry owned by a physical buoy device."""

from ..shared.battery import (
    BATTERY_MAX_PERCENT,
    BATTERY_MIN_PERCENT,
    BatteryTelemetrySnapshot,
)
from ..shared.percentages import validate_percentage


__all__ = [
    "BATTERY_MAX_PERCENT",
    "BATTERY_MIN_PERCENT",
    "BatteryTelemetrySnapshot",
    "validate_battery_percentage",
]


def validate_battery_percentage(value: float, label: str = "Battery percentage") -> None:
    """Reject battery readings outside the finite physical percentage range."""
    validate_percentage(value, label)
