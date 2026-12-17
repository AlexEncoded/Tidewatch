"""Shared geospatial telemetry contracts and coordinate constraints."""

from dataclasses import dataclass
from datetime import datetime

from .device import DEVICE_ID_MAX_LENGTH, DEVICE_ID_MIN_LENGTH
from .time_rules import assume_utc_if_naive

LATITUDE_MIN = -90
LATITUDE_MAX = 90
LONGITUDE_MIN = -180
LONGITUDE_MAX = 180

GNSS_ALTITUDE_MIN_METERS = -1000
GNSS_ALTITUDE_MAX_METERS = 20000
GNSS_SPEED_MIN_MPS = 0
GNSS_SPEED_MAX_MPS = 100
GNSS_VELOCITY_MIN_MPS = -100
GNSS_VELOCITY_MAX_MPS = 100
GNSS_HDOP_MIN = 0
GNSS_HDOP_MAX = 100
GNSS_SATELLITES_MIN = 0
GNSS_SATELLITES_MAX = 100


@dataclass(frozen=True)
class LocationTelemetrySnapshot:
    """One validated position and GNSS telemetry sample."""

    buoy_id: str
    latitude: float
    longitude: float
    measured_at: datetime
    altitude_meters: float | None = None
    speed_mps: float | None = None
    velocity_east_mps: float | None = None
    velocity_north_mps: float | None = None
    velocity_up_mps: float | None = None
    hdop: float | None = None
    satellites: int | None = None
    device_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "measured_at", assume_utc_if_naive(self.measured_at))
        if self.device_id is not None and not (
            DEVICE_ID_MIN_LENGTH <= len(self.device_id) <= DEVICE_ID_MAX_LENGTH
        ):
            raise ValueError(
                f"Device ID must contain between {DEVICE_ID_MIN_LENGTH} "
                f"and {DEVICE_ID_MAX_LENGTH} characters"
            )
        if not LATITUDE_MIN <= self.latitude <= LATITUDE_MAX:
            raise ValueError(
                f"Latitude must be between {LATITUDE_MIN} and {LATITUDE_MAX} degrees"
            )
        if not LONGITUDE_MIN <= self.longitude <= LONGITUDE_MAX:
            raise ValueError(
                f"Longitude must be between {LONGITUDE_MIN} and {LONGITUDE_MAX} degrees"
            )
        if self.altitude_meters is not None and not (
            GNSS_ALTITUDE_MIN_METERS
            <= self.altitude_meters
            <= GNSS_ALTITUDE_MAX_METERS
        ):
            raise ValueError(
                f"GNSS altitude must be between {GNSS_ALTITUDE_MIN_METERS} and "
                f"{GNSS_ALTITUDE_MAX_METERS} meters"
            )
        if self.speed_mps is not None and not (
            GNSS_SPEED_MIN_MPS <= self.speed_mps <= GNSS_SPEED_MAX_MPS
        ):
            raise ValueError(
                f"GNSS speed must be between {GNSS_SPEED_MIN_MPS} and "
                f"{GNSS_SPEED_MAX_MPS} m/s"
            )
        for axis in ("east", "north", "up"):
            velocity = getattr(self, f"velocity_{axis}_mps")
            if velocity is not None and not (
                GNSS_VELOCITY_MIN_MPS <= velocity <= GNSS_VELOCITY_MAX_MPS
            ):
                raise ValueError(
                    f"GNSS {axis} velocity must be between "
                    f"{GNSS_VELOCITY_MIN_MPS} and {GNSS_VELOCITY_MAX_MPS} m/s"
                )
        if self.hdop is not None and not GNSS_HDOP_MIN < self.hdop <= GNSS_HDOP_MAX:
            raise ValueError(
                f"GNSS HDOP must be greater than {GNSS_HDOP_MIN} and at most {GNSS_HDOP_MAX}"
            )
        if self.satellites is not None and not (
            GNSS_SATELLITES_MIN <= self.satellites <= GNSS_SATELLITES_MAX
        ):
            raise ValueError(
                f"GNSS satellite count must be between {GNSS_SATELLITES_MIN} and "
                f"{GNSS_SATELLITES_MAX}"
            )
