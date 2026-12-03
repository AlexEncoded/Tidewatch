"""Shared physical-device identity constraints and telemetry channels."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, get_args

SensorChannel = Literal["A", "B"]
VALID_SENSOR_CHANNELS = frozenset(get_args(SensorChannel))
DEVICE_ID_MIN_LENGTH = 1
DEVICE_ID_MAX_LENGTH = 100
SENSOR_ID_MAX_LENGTH = 100
DEVICE_FIRMWARE_MAX_LENGTH = 50
DeviceOperationalStatus = Literal["active", "maintenance", "inactive"]


@dataclass(frozen=True)
class DeviceSnapshot:
    """Shared view of a registered physical device."""

    buoy_id: str
    device_id: str
    sensor_channel: SensorChannel
    registered_at: datetime
    firmware_version: str | None = None
    status: DeviceOperationalStatus = "active"
    last_seen_at: datetime | None = None


class DeviceOwnershipError(ValueError):
    """Raised when telemetry references an unknown or foreign device."""


def validate_sensor_channel_assignment(
    registered_channel: SensorChannel,
    channels: Iterable[SensorChannel],
    telemetry_name: str = "Telemetry",
) -> None:
    """Ensure telemetry sensor channels match a registered device channel."""
    if any(channel != registered_channel for channel in channels):
        raise ValueError(
            f"{telemetry_name} channel must match physical device channel "
            f"{registered_channel}"
        )


@dataclass(frozen=True)
class DeviceHealthSnapshot:
    """Shared device identity and heartbeat-health projection."""

    buoy_id: str
    device_id: str
    sensor_channel: SensorChannel
    status: DeviceOperationalStatus
    is_stale: bool
    last_seen_at: datetime | None = None
    age_seconds: float | None = None
