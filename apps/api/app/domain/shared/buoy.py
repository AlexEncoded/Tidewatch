"""Shared buoy identity contracts."""

from dataclasses import dataclass
from datetime import datetime

from .buoy_status import BuoyOperationalStatus


@dataclass(frozen=True)
class BuoyIdentitySnapshot:
    """Minimal buoy identity shared with non-fleet application contexts."""

    buoy_id: str
    name: str


@dataclass(frozen=True)
class BuoySnapshot:
    """Shared buoy identity, location, and operational-state projection."""

    buoy_id: str
    name: str
    latitude: float | None
    longitude: float | None
    status: BuoyOperationalStatus
    last_seen_at: datetime | None
    created_at: datetime
