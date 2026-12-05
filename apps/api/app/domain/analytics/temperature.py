"""Temperature trends and anomaly analysis."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from statistics import fmean
from typing import Literal, Protocol, TypeVar

from ..shared.reading_quality import ReadingQuality
from ..shared.temperature import (
    SEA_TEMPERATURE_MAX_CELSIUS,
    SEA_TEMPERATURE_MIN_CELSIUS,
)

TemperatureTrend = Literal["insufficient_data", "rising", "falling", "stable"]


class TemperatureReading(Protocol):
    """Fields from a temperature sample needed by analysis."""

    temperature_celsius: float
    quality: ReadingQuality


TemperatureReadingT = TypeVar("TemperatureReadingT", bound=TemperatureReading)


@dataclass(frozen=True)
class TemperatureEstimate:
    sample_count: int
    latest_temperature: float | None = None
    average_temperature: float | None = None
    minimum_temperature: float | None = None
    maximum_temperature: float | None = None
    change_celsius: float | None = None
    trend: TemperatureTrend = "insufficient_data"
    is_anomaly: bool = False
    anomaly_reason: str | None = None


@dataclass(frozen=True)
class TemperatureAnalysisSnapshot:
    """Domain result exposed by the historical temperature use case."""

    buoy_id: str
    sample_count: int
    latest_temperature: float | None = None
    average_temperature: float | None = None
    minimum_temperature: float | None = None
    maximum_temperature: float | None = None
    change_celsius: float | None = None
    trend: TemperatureTrend = "insufficient_data"
    is_anomaly: bool = False
    anomaly_reason: str | None = None


def estimate_temperature(values: Sequence[float], threshold: float) -> TemperatureEstimate:
    """Calculate trend and outlier status from newest-first temperatures."""
    if not isfinite(threshold) or threshold <= 0:
        raise ValueError("Temperature anomaly threshold must be a positive finite number")
    for value in values:
        if (
            not isfinite(value)
            or not SEA_TEMPERATURE_MIN_CELSIUS
            <= value
            <= SEA_TEMPERATURE_MAX_CELSIUS
        ):
            raise ValueError(
                "Sea temperature must be between "
                f"{SEA_TEMPERATURE_MIN_CELSIUS} and "
                f"{SEA_TEMPERATURE_MAX_CELSIUS} °C"
            )
    if not values:
        return TemperatureEstimate(sample_count=0)

    latest = values[0]
    change = round(latest - values[-1], 2)
    average = fmean(values)
    is_anomaly = len(values) >= 3 and abs(latest - average) > threshold
    trend = "insufficient_data"
    if len(values) >= 2:
        if change > 0.2:
            trend = "rising"
        elif change < -0.2:
            trend = "falling"
        else:
            trend = "stable"

    return TemperatureEstimate(
        sample_count=len(values),
        latest_temperature=latest,
        average_temperature=round(average, 2),
        minimum_temperature=min(values),
        maximum_temperature=max(values),
        change_celsius=change,
        trend=trend,
        is_anomaly=is_anomaly,
        anomaly_reason=(
            f"Latest reading differs from the recent average by more than {threshold:.2f} °C"
            if is_anomaly
            else None
        ),
    )


def valid_temperature_readings(
    readings: Sequence[TemperatureReadingT],
) -> list[TemperatureReadingT]:
    """Exclude invalid-quality readings while retaining good and suspect data."""
    return [reading for reading in readings if reading.quality != "invalid"]


def analyze_temperature_samples(
    buoy_id: str,
    readings: Sequence[TemperatureReading],
    threshold: float,
) -> TemperatureAnalysisSnapshot:
    """Filter invalid samples and build the public analysis snapshot."""
    usable_readings = valid_temperature_readings(readings)
    estimate = estimate_temperature(
        [reading.temperature_celsius for reading in usable_readings], threshold
    )
    return TemperatureAnalysisSnapshot(
        buoy_id=buoy_id,
        sample_count=estimate.sample_count,
        latest_temperature=estimate.latest_temperature,
        average_temperature=estimate.average_temperature,
        minimum_temperature=estimate.minimum_temperature,
        maximum_temperature=estimate.maximum_temperature,
        change_celsius=estimate.change_celsius,
        trend=estimate.trend,
        is_anomaly=estimate.is_anomaly,
        anomaly_reason=estimate.anomaly_reason,
    )
