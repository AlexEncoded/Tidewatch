"""HTTP helpers for channel-filtered sensor reading queries."""

from collections.abc import Callable, Sequence
from typing import TypeVar, cast

from fastapi import HTTPException, status

from ....application.sensors.sensor_reading_queries import (
    SensorChannel,
    SensorReading,
    SensorReadingReader,
    list_sensor_readings as query_sensor_readings,
)

ReadingT = TypeVar("ReadingT", bound=SensorReading)


def list_sensor_readings_or_404(
    gateway: SensorReadingReader,
    list_readings: Callable[[str, int, SensorChannel | None], Sequence[ReadingT]],
    buoy_id: str,
    limit: int,
    sensor_channel: str,
) -> list[ReadingT]:
    """List one sensor family, returning HTTP 404 when the buoy is unknown."""
    readings = query_sensor_readings(
        gateway,
        list_readings,
        buoy_id,
        limit,
        cast(SensorChannel, sensor_channel),
    )
    if readings is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found"
        )
    return list(readings)
