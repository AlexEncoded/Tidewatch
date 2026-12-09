"""Application queries for a buoy's location history."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from ...domain.shared.location import LocationTelemetrySnapshot
from .ports import BuoyLocationHistoryReader
from .location_queries import (
    InvalidLocationTimeRange as InvalidBuoyLocationTimeRange,
    validate_location_time_range,
)


class BuoyLocationRecord(Protocol):
    """Structural location fields exposed to inbound query adapters."""

    buoy_id: str
    latitude: float
    longitude: float
    measured_at: datetime
    altitude_meters: float | None
    speed_mps: float | None
    velocity_east_mps: float | None
    velocity_north_mps: float | None
    velocity_up_mps: float | None
    hdop: float | None
    satellites: int | None
    device_id: str | None


def list_buoy_locations(
    reader: BuoyLocationHistoryReader,
    buoy_id: str,
    limit: int,
    since: datetime | None = None,
    until: datetime | None = None,
) -> Sequence[LocationTelemetrySnapshot] | None:
    """Return filtered location history, or ``None`` if the buoy is unknown."""
    validate_location_time_range(since, until)
    if not reader.buoy_exists(buoy_id):
        return None
    return reader.list_locations(buoy_id, limit, since, until)
