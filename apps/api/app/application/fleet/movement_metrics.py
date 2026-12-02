"""Application metrics for buoy movement derived from location history."""

from ...domain.fleet.movement import estimate_movement
from ..shared.metrics import TelemetryMetrics
from .ports import LocationTelemetryReader


def record_buoy_movement_metrics(
    reader: LocationTelemetryReader,
    metrics: TelemetryMetrics,
    buoy_id: str,
) -> None:
    """Estimate movement from recent locations and publish its speed metric."""
    movement = estimate_movement(reader.list_locations(buoy_id, 50))
    if movement.average_speed_mps is not None:
        metrics.metric("buoy_movement_speed_mps").labels(buoy_id=buoy_id).set(
            movement.average_speed_mps
        )
