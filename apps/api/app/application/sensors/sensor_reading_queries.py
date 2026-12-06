"""Application queries for channel-filtered sensor telemetry."""

from collections.abc import Callable, Sequence
from typing import Protocol, TypeVar

from ...domain.shared.device import SensorChannel


class SensorReadingReader(Protocol):
    """Shared buoy-existence contract for sensor-reading queries."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...


class SensorReading(Protocol):
    """Minimal reading contract required by channel-filtered HTTP queries."""

    sensor_channel: SensorChannel


ReadingT = TypeVar("ReadingT", bound=SensorReading)


def list_sensor_readings(
    reader: SensorReadingReader,
    list_readings: Callable[
        [str, int, SensorChannel | None], Sequence[ReadingT]
    ],
    buoy_id: str,
    limit: int,
    sensor_channel: SensorChannel | None,
) -> Sequence[ReadingT] | None:
    """Validate buoy existence and query one telemetry family through its port."""
    if not reader.buoy_exists(buoy_id):
        return None
    return list_readings(buoy_id, limit, sensor_channel)
