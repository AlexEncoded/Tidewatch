"""Application use case for changing a buoy's operational status."""

from ...domain.fleet.buoy import BuoyStatusCommand
from ...domain.shared.buoy import BuoySnapshot
from ...domain.shared.buoy_status import BuoyOperationalStatus
from .ports import BuoyStatusRegistry


def update_buoy_status(
    registry: BuoyStatusRegistry,
    buoy_id: str,
    status: BuoyOperationalStatus,
) -> BuoySnapshot | None:
    """Update the buoy status, returning ``None`` when it does not exist."""
    return registry.update_buoy_status(buoy_id, BuoyStatusCommand(status))
