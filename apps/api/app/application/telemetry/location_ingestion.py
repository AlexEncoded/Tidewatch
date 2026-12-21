"""Application use case for location data inside a telemetry batch."""

from collections.abc import Mapping
from typing import Any

from .ingestion import build_location_snapshot
from .ports import (
    TelemetryIngestionGateway,
    TelemetryMetrics,
    TelemetryMovementMetricsRecorder,
)


def ingest_location_reading(
    buoy_id: str,
    payload: Mapping[str, Any],
    device_id: str | None,
    *,
    gateway: TelemetryIngestionGateway,
    metrics: TelemetryMetrics,
    record_movement: TelemetryMovementMetricsRecorder,
) -> None:
    """Persist a GNSS location, publish its metrics, and update movement."""
    location = build_location_snapshot(buoy_id, dict(payload), device_id)
    gateway.add_location(location)
    if location.altitude_meters is not None:
        metrics.metric("current_gnss_altitude_meters").labels(
            buoy_id=buoy_id
        ).set(location.altitude_meters)
    if location.speed_mps is not None:
        metrics.metric("current_gnss_speed_mps").labels(
            buoy_id=buoy_id
        ).set(location.speed_mps)
    for axis in ("east", "north", "up"):
        velocity = getattr(location, f"velocity_{axis}_mps")
        if velocity is not None:
            metrics.metric(f"current_gnss_velocity_{axis}_mps").labels(
                buoy_id=buoy_id
            ).set(velocity)
    if location.hdop is not None:
        metrics.metric("current_gnss_hdop").labels(buoy_id=buoy_id).set(
            location.hdop
        )
    if location.satellites is not None:
        metrics.metric("current_gnss_satellites").labels(buoy_id=buoy_id).set(
            location.satellites
        )
    record_movement(gateway, metrics, buoy_id)
