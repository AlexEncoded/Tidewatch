"""HTTP contracts for buoy battery telemetry and health."""

from datetime import datetime, timezone
from ....domain.shared.analysis import AnalysisConfidence
from ....domain.shared.battery import BATTERY_MAX_PERCENT, BATTERY_MIN_PERCENT
from ....domain.sensors.battery_health import BatteryHealthStatus
from ....domain.shared.device import DEVICE_ID_MAX_LENGTH, DEVICE_ID_MIN_LENGTH, SensorChannel
from .base import MeasuredAtSchema

from pydantic import BaseModel, Field


class BatteryReadingCreate(MeasuredAtSchema):
    battery_percent: float = Field(
        ge=BATTERY_MIN_PERCENT,
        le=BATTERY_MAX_PERCENT,
    )
    device_id: SensorChannel = "A"
    physical_device_id: str | None = Field(
        default=None,
        min_length=DEVICE_ID_MIN_LENGTH,
        max_length=DEVICE_ID_MAX_LENGTH,
    )
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BatteryReading(BatteryReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class BatteryHealth(BaseModel):
    buoy_id: str
    status: BatteryHealthStatus
    device_a_percent: float | None = None
    device_b_percent: float | None = None
    delta_percent: float | None = None
    degraded_devices: list[SensorChannel] = []
    checked_at: datetime


class BatteryAnalysis(BaseModel):
    buoy_id: str
    device_id: str
    sample_count: int
    latest_percent: float | None = None
    oldest_percent: float | None = None
    change_percent: float | None = None
    discharge_rate_percent_per_hour: float | None = None
    estimated_hours_remaining: float | None = None
    confidence: AnalysisConfidence = "insufficient_data"
