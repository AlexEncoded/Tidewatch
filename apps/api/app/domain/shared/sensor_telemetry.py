"""Shared invariants for telemetry snapshots from physical devices."""

from datetime import datetime, timezone

from ..shared.device import (
    DEVICE_ID_MAX_LENGTH,
    DEVICE_ID_MIN_LENGTH,
    SENSOR_ID_MAX_LENGTH,
    DEVICE_FIRMWARE_MAX_LENGTH,
    SensorChannel,
    VALID_SENSOR_CHANNELS,
)
from ..shared.reading_quality import (
    ReadingQuality,
    VALID_READING_QUALITIES,
)


class SensorTelemetrySnapshot:
    """Runtime invariants shared by snapshots for redundant sensors."""

    buoy_id: str
    measured_at: datetime
    sensor_channel: SensorChannel
    quality: ReadingQuality
    device_id: str | None
    sensor_id: str | None
    firmware_version: str | None

    def __post_init__(self) -> None:
        if self.measured_at.tzinfo is None or self.measured_at.utcoffset() is None:
            object.__setattr__(
                self, "measured_at", self.measured_at.replace(tzinfo=timezone.utc)
            )
        if self.sensor_channel not in VALID_SENSOR_CHANNELS:
            raise ValueError(f"Unsupported sensor channel {self.sensor_channel!r}")
        if self.quality not in VALID_READING_QUALITIES:
            raise ValueError(f"Unsupported reading quality {self.quality!r}")
        device_id = _validate_device_id(getattr(self, "device_id", None))
        if device_id is not None:
            object.__setattr__(self, "device_id", device_id)
        sensor_id = getattr(self, "sensor_id", None)
        if sensor_id is not None:
            sensor_id = sensor_id.strip()
            if not sensor_id:
                raise ValueError("Sensor ID must not be blank")
            if len(sensor_id) > SENSOR_ID_MAX_LENGTH:
                raise ValueError(f"Sensor ID must be at most {SENSOR_ID_MAX_LENGTH} characters")
            object.__setattr__(self, "sensor_id", sensor_id)
        firmware_version = getattr(self, "firmware_version", None)
        if firmware_version is not None:
            firmware_version = firmware_version.strip()
            if not firmware_version:
                raise ValueError("Firmware version must not be blank")
            if len(firmware_version) > DEVICE_FIRMWARE_MAX_LENGTH:
                raise ValueError(
                    f"Firmware version must be at most {DEVICE_FIRMWARE_MAX_LENGTH} characters"
                )
            object.__setattr__(self, "firmware_version", firmware_version)


def _validate_device_id(device_id: str | None) -> str | None:
    if device_id is None:
        return None
    device_id = device_id.strip()
    if not device_id:
        raise ValueError("Device ID must not be blank")
    if not DEVICE_ID_MIN_LENGTH <= len(device_id) <= DEVICE_ID_MAX_LENGTH:
        raise ValueError(
            f"Device ID must contain between {DEVICE_ID_MIN_LENGTH} "
            f"and {DEVICE_ID_MAX_LENGTH} characters"
        )
    return device_id
