"""Domain rules for the physical devices assigned to a buoy."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from ..shared.device import (
    DEVICE_FIRMWARE_MAX_LENGTH,
    DEVICE_ID_MAX_LENGTH,
    DEVICE_ID_MIN_LENGTH,
    SENSOR_ID_MAX_LENGTH,
    DeviceOperationalStatus,
    DeviceOwnershipError,
    DeviceSnapshot,
    SensorChannel,
    VALID_SENSOR_CHANNELS,
    validate_sensor_channel_assignment,
)

DeviceSensorChannel = SensorChannel


class DeviceRegistrationConflict(ValueError):
    """Raised when a device registration violates a buoy invariant."""


@dataclass(frozen=True)
class DeviceRegistrationCommand:
    """Domain input for registering a physical device."""

    device_id: str
    sensor_channel: DeviceSensorChannel
    firmware_version: str | None = None

    def __post_init__(self) -> None:
        normalized_device_id = self.device_id.strip()
        if not normalized_device_id:
            raise ValueError("Device ID must not be blank")
        if not DEVICE_ID_MIN_LENGTH <= len(normalized_device_id) <= DEVICE_ID_MAX_LENGTH:
            raise ValueError(
                f"Device ID must contain between {DEVICE_ID_MIN_LENGTH} "
                f"and {DEVICE_ID_MAX_LENGTH} characters"
            )
        object.__setattr__(self, "device_id", normalized_device_id)
        if self.sensor_channel not in ("A", "B"):
            raise ValueError("Device sensor channel must be A or B")
        if self.firmware_version is not None:
            normalized_firmware_version = self.firmware_version.strip()
            if not normalized_firmware_version:
                raise ValueError("Firmware version must not be blank")
            if len(normalized_firmware_version) > DEVICE_FIRMWARE_MAX_LENGTH:
                raise ValueError(
                    f"Firmware version must contain at most {DEVICE_FIRMWARE_MAX_LENGTH} characters"
                )
            object.__setattr__(self, "firmware_version", normalized_firmware_version)


@dataclass(frozen=True)
class DeviceStatusCommand:
    """Domain input for changing a device operational status."""

    status: DeviceOperationalStatus

    def __post_init__(self) -> None:
        if self.status not in ("active", "maintenance", "inactive"):
            raise ValueError(f"Unsupported device status {self.status!r}")


def validate_device_ownership(device: DeviceSnapshot | None, buoy_id: str) -> None:
    """Ensure a telemetry device belongs to the buoy receiving the data."""
    if device is None or device.buoy_id != buoy_id:
        raise DeviceOwnershipError("Device not found")


def validate_telemetry_device_channel(
    device: DeviceSnapshot,
    channels: Iterable[SensorChannel],
    telemetry_name: str = "Telemetry",
) -> None:
    """Ensure all telemetry channels match their registered physical device."""
    validate_sensor_channel_assignment(device.sensor_channel, channels, telemetry_name)


def validate_device_registration(
    device_id: str,
    sensor_channel: SensorChannel,
    existing_devices: Iterable[DeviceSnapshot],
    existing_registered_device: DeviceSnapshot | None = None,
) -> None:
    """Validate uniqueness of a device and its redundant sensor channel."""
    if (
        existing_registered_device is not None
        and existing_registered_device.device_id == device_id
    ):
        raise DeviceRegistrationConflict("Device already registered")
    devices = list(existing_devices)
    if any(device.device_id == device_id for device in devices):
        raise DeviceRegistrationConflict("Device already registered")
    if any(device.sensor_channel == sensor_channel for device in devices):
        raise DeviceRegistrationConflict("Sensor channel already registered")
