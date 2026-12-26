"""Application ports for checking and refreshing buoy activity."""

from datetime import datetime
from typing import Protocol


class BuoyActivityTracker(Protocol):
    """Expose the buoy operations needed while storing sensor telemetry."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def mark_buoy_seen_by_id(self, buoy_id: str, seen_at: datetime) -> object | None:
        ...
