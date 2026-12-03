"""Compatibility exports for the shared geospatial telemetry contract."""

from ..shared.location import (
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
    LATITUDE_MAX,
    LATITUDE_MIN,
    LONGITUDE_MAX,
    LONGITUDE_MIN,
    LocationTelemetrySnapshot,
)
from ..shared.device import DEVICE_ID_MAX_LENGTH, DEVICE_ID_MIN_LENGTH
