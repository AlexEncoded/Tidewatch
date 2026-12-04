"""Domain representation and validation for sea-temperature telemetry."""

from dataclasses import dataclass
from datetime import datetime

from ..shared.device import SensorChannel
from ..shared.reading_quality import ReadingQuality
from ..shared.sensor_telemetry import SensorTelemetrySnapshot
from ..shared.temperature import (
    SEA_TEMPERATURE_MAX_CELSIUS,
    SEA_TEMPERATURE_MIN_CELSIUS,
)


@dataclass(frozen=True)
class TemperatureTelemetrySnapshot(SensorTelemetrySnapshot):
    """Domain representation of one measured water temperature."""

    buoy_id: str
    temperature_celsius: float
    measured_at: datetime
    sensor_channel: SensorChannel = "A"
    device_id: str | None = None
    sensor_id: str | None = None
    firmware_version: str | None = None
    quality: ReadingQuality = "good"

    def __post_init__(self) -> None:
        super().__post_init__()
        if not SEA_TEMPERATURE_MIN_CELSIUS <= self.temperature_celsius <= SEA_TEMPERATURE_MAX_CELSIUS:
            raise ValueError(
                "Sea temperature must be between "
                f"{SEA_TEMPERATURE_MIN_CELSIUS} and {SEA_TEMPERATURE_MAX_CELSIUS} °C"
            )
