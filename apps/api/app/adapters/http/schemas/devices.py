"""HTTP contracts for buoy device management."""

from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator, model_validator

from ....domain.shared.device import (
    DEVICE_FIRMWARE_MAX_LENGTH,
    DEVICE_ID_MAX_LENGTH,
    DEVICE_ID_MIN_LENGTH,
    DeviceOperationalStatus,
    SensorChannel,
)
from .base import MeasuredAtSchema


class DeviceCreate(BaseModel):
    device_id: str = Field(min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_channel: SensorChannel
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)

    @field_validator("device_id", mode="before")
    @classmethod
    def device_id_must_not_be_blank(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            raise ValueError("Device ID must not be blank")
        return value

    @field_validator("firmware_version", mode="before")
    @classmethod
    def firmware_version_must_not_be_blank(cls, value: object) -> object:
        if value is None or not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            raise ValueError("Firmware version must not be blank")
        return value


class DeviceStatusUpdate(BaseModel):
    status: DeviceOperationalStatus


class DeviceRuntimeTelemetry(MeasuredAtSchema):
    cpu_usage_percent: float = Field(ge=0, le=100)
    memory_usage_percent: float = Field(ge=0, le=100)
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class DeviceCommunicationTelemetry(MeasuredAtSchema):
    packet_loss_percent: float | None = Field(default=None, ge=0, le=100)
    round_trip_latency_ms: float | None = Field(default=None, ge=0, le=600_000)
    signal_strength_dbm: float | None = Field(default=None, ge=-150, le=0)
    signal_to_noise_ratio_db: float | None = Field(default=None, ge=-30, le=100)
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def require_a_communication_measurement(self) -> "DeviceCommunicationTelemetry":
        if all(
            measurement is None
            for measurement in (
                self.packet_loss_percent,
                self.round_trip_latency_ms,
                self.signal_strength_dbm,
                self.signal_to_noise_ratio_db,
            )
        ):
            raise ValueError("At least one communication measurement is required")
        return self


class Device(BaseModel):
    buoy_id: str
    device_id: str
    sensor_channel: SensorChannel
    firmware_version: str | None = None
    status: DeviceOperationalStatus = "active"
    registered_at: datetime
    last_seen_at: datetime | None = None

    model_config = {"from_attributes": True}


class DeviceHealth(BaseModel):
    buoy_id: str
    device_id: str
    sensor_channel: SensorChannel
    status: DeviceOperationalStatus
    last_seen_at: datetime | None = None
    age_seconds: float | None = None
    is_stale: bool
