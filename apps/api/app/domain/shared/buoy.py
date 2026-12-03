"""Shared buoy identity contracts."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BuoyIdentitySnapshot:
    """Minimal buoy identity shared with non-fleet application contexts."""

    buoy_id: str
    name: str
