"""HTTP contracts for buoy fleet operations."""

from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator

from ....domain.fleet.buoy import (
    BUOY_NAME_MAX_LENGTH,
    BUOY_NAME_MIN_LENGTH,
)
from ....domain.shared.device import DEVICE_ID_MAX_LENGTH, DEVICE_ID_MIN_LENGTH
from ....domain.shared.buoy_status import BuoyOperationalStatus
from ....domain.shared.analysis import AnalysisConfidence
from ....domain.shared.location import (
    LATITUDE_MAX,
    LATITUDE_MIN,
    LONGITUDE_MAX,
    LONGITUDE_MIN,
    GNSS_ALTITUDE_MAX_METERS,
    GNSS_ALTITUDE_MIN_METERS,
    GNSS_HDOP_MAX,
    GNSS_HDOP_MIN,
    GNSS_SATELLITES_MAX,
    GNSS_SATELLITES_MIN,
    GNSS_SPEED_MAX_MPS,
    GNSS_SPEED_MIN_MPS,
    GNSS_VELOCITY_MAX_MPS,
    GNSS_VELOCITY_MIN_MPS,
)
from .base import MeasuredAtSchema


class BuoyCreate(BaseModel):
    name: str = Field(min_length=BUOY_NAME_MIN_LENGTH, max_length=BUOY_NAME_MAX_LENGTH)
    latitude: float | None = Field(default=None, ge=LATITUDE_MIN, le=LATITUDE_MAX)
    longitude: float | None = Field(default=None, ge=LONGITUDE_MIN, le=LONGITUDE_MAX)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class BuoyStatusUpdate(BaseModel):
    status: BuoyOperationalStatus


class BuoyLocationUpdate(MeasuredAtSchema):
    latitude: float = Field(ge=LATITUDE_MIN, le=LATITUDE_MAX)
    longitude: float = Field(ge=LONGITUDE_MIN, le=LONGITUDE_MAX)


class BuoyLocationReadingCreate(BuoyLocationUpdate):
    altitude_meters: float | None = Field(
        default=None,
        ge=GNSS_ALTITUDE_MIN_METERS,
        le=GNSS_ALTITUDE_MAX_METERS,
    )
    speed_mps: float | None = Field(
        default=None,
        ge=GNSS_SPEED_MIN_MPS,
        le=GNSS_SPEED_MAX_MPS,
    )
    velocity_east_mps: float | None = Field(
        default=None,
        ge=GNSS_VELOCITY_MIN_MPS,
        le=GNSS_VELOCITY_MAX_MPS,
    )
    velocity_north_mps: float | None = Field(
        default=None,
        ge=GNSS_VELOCITY_MIN_MPS,
        le=GNSS_VELOCITY_MAX_MPS,
    )
    velocity_up_mps: float | None = Field(
        default=None,
        ge=GNSS_VELOCITY_MIN_MPS,
        le=GNSS_VELOCITY_MAX_MPS,
    )
    hdop: float | None = Field(default=None, gt=GNSS_HDOP_MIN, le=GNSS_HDOP_MAX)
    satellites: int | None = Field(
        default=None,
        ge=GNSS_SATELLITES_MIN,
        le=GNSS_SATELLITES_MAX,
    )
    device_id: str | None = Field(
        default=None,
        min_length=DEVICE_ID_MIN_LENGTH,
        max_length=DEVICE_ID_MAX_LENGTH,
    )
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BuoyLocationReading(BuoyLocationReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class Buoy(BaseModel):
    id: str
    name: str
    latitude: float | None = None
    longitude: float | None = None
    status: BuoyOperationalStatus = "active"
    last_seen_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class BuoyHealth(BaseModel):
    buoy_id: str
    buoy_name: str
    status: BuoyOperationalStatus
    last_seen_at: datetime | None = None
    age_seconds: float | None = None
    is_stale: bool


class MovementAnalysis(BaseModel):
    buoy_id: str
    sample_count: int
    distance_travelled_m: float | None = None
    displacement_m: float | None = None
    average_speed_mps: float | None = None
    confidence: AnalysisConfidence = "insufficient_data"
