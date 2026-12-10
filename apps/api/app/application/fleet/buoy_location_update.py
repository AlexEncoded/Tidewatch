"""Application workflow for recording buoy location and refreshing movement."""

from dataclasses import dataclass

from ...domain.fleet.buoy import BuoyLocationCommand
from ...domain.shared.buoy import BuoySnapshot
from ...domain.fleet.movement import MovementAnalysisSnapshot
from .movement_analysis import analyze_movement_for_buoy
from .ports import MovementAnalysisReader
from .ports import BuoyLocationUpdater, FleetMetrics


@dataclass(frozen=True)
class BuoyLocationUpdateResult:
    buoy: BuoySnapshot
    movement: MovementAnalysisSnapshot


def update_buoy_location(
    updater: BuoyLocationUpdater,
    movement_reader: MovementAnalysisReader,
    buoy_id: str,
    command: BuoyLocationCommand,
) -> BuoyLocationUpdateResult | None:
    """Persist new coordinates and calculate recent movement for the buoy."""
    buoy = updater.update_buoy_location(buoy_id, command)
    if buoy is None:
        return None
    movement = analyze_movement_for_buoy(movement_reader, buoy_id, 50)
    return BuoyLocationUpdateResult(buoy=buoy, movement=movement)


def update_buoy_location_and_publish_movement(
    updater: BuoyLocationUpdater,
    movement_reader: MovementAnalysisReader,
    metrics: FleetMetrics,
    buoy_id: str,
    latitude: float,
    longitude: float,
) -> BuoyLocationUpdateResult | None:
    """Update location, analyze movement, and publish a known speed metric."""
    command = BuoyLocationCommand(latitude, longitude)
    result = update_buoy_location(updater, movement_reader, buoy_id, command)
    if result is None:
        return None
    if result.movement.average_speed_mps is not None:
        metrics.record_buoy_movement(buoy_id, result.movement.average_speed_mps)
    return result
