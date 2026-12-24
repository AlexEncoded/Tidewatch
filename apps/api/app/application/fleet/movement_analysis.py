"""Application service for the movement-analysis use case."""

from ...domain.fleet.movement import MovementAnalysisSnapshot, estimate_movement
from .ports import MovementAnalysisReader


def analyze_movement_for_buoy(
    reader: MovementAnalysisReader,
    buoy_id: str,
    window: int,
) -> MovementAnalysisSnapshot:
    """Run movement analysis through a persistence port."""
    estimate = estimate_movement(reader.list_locations(buoy_id, window))
    return MovementAnalysisSnapshot(
        buoy_id=buoy_id,
        sample_count=estimate.sample_count,
        distance_travelled_m=estimate.distance_travelled_m,
        displacement_m=estimate.displacement_m,
        average_speed_mps=estimate.average_speed_mps,
        confidence=estimate.confidence,
    )


def analyze_movement_if_buoy_exists(
    reader: MovementAnalysisReader,
    buoy_id: str,
    window: int,
) -> MovementAnalysisSnapshot | None:
    """Analyze a buoy only when it exists in the fleet registry."""
    if not reader.buoy_exists(buoy_id):
        return None
    return analyze_movement_for_buoy(reader, buoy_id, window)
