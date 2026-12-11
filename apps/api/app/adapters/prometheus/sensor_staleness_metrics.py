"""Configure optional per-family sensor staleness metrics."""

from collections.abc import Iterable, Mapping
import time

from ...domain.shared.sensor_family import SensorFamily
from .instruments import (
    sensor_freshness_monitoring_started_timestamp_seconds,
    sensor_staleness_threshold_seconds,
)


def initialize_sensor_staleness_threshold_metrics(
    thresholds: Mapping[SensorFamily, float],
    buoy_ids: list[str] | tuple[str, ...] = (),
    *,
    monitoring_started_at: float | None = None,
) -> None:
    """Publish configured limits and startup baselines for known buoy channels."""
    sensor_staleness_threshold_seconds.clear()
    sensor_freshness_monitoring_started_timestamp_seconds.clear()
    started_at = monitoring_started_at if monitoring_started_at is not None else time.time()
    for family, threshold_seconds in thresholds.items():
        sensor_staleness_threshold_seconds.labels(sensor_family=family).set(
            threshold_seconds
        )
    for buoy_id in buoy_ids:
        record_buoy_sensor_freshness_monitoring_started(
            buoy_id, thresholds, monitoring_started_at=started_at
        )


def record_buoy_sensor_freshness_monitoring_started(
    buoy_id: str,
    families: Iterable[SensorFamily],
    *,
    monitoring_started_at: float | None = None,
) -> None:
    """Start freshness tracking for each configured family and buoy channel."""
    started_at = (
        monitoring_started_at
        if monitoring_started_at is not None
        else time.time()
    )
    for family in families:
        for channel in ("A", "B"):
            sensor_freshness_monitoring_started_timestamp_seconds.labels(
                buoy_id=buoy_id,
                sensor_family=family,
                sensor_channel=channel,
            ).set(started_at)
