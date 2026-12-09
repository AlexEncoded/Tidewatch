"""Application helpers for normalising incoming telemetry batches."""

from functools import wraps
from inspect import signature
from typing import Callable, ParamSpec, TypeVar, cast

from .ports import TelemetryBatchUnitOfWork
from ...domain.shared.battery import BatteryTelemetrySnapshot
from ...domain.shared.location import LocationTelemetrySnapshot
from ...domain.shared.telemetry_family import (
    TELEMETRY_RESULT_FAMILIES,
    TelemetryResultFamily,
)
from ..shared.telemetry_provenance import with_device_provenance

P = ParamSpec("P")
R = TypeVar("R")


def atomic_telemetry_batch(function: Callable[P, R]) -> Callable[P, R]:
    """Execute one ingestion operation through its transaction port."""
    function_signature = signature(function)

    @wraps(function)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        bound = function_signature.bind_partial(*args, **kwargs)
        unit_of_work = bound.arguments.get("unit_of_work")
        if unit_of_work is None:
            raise RuntimeError("Telemetry ingestion requires a unit of work")
        return cast(
            TelemetryBatchUnitOfWork, unit_of_work
        ).run_atomically(lambda: function(*args, **kwargs))

    return cast(Callable[P, R], wrapped)


TELEMETRY_FAMILIES = TELEMETRY_RESULT_FAMILIES


def build_location_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> LocationTelemetrySnapshot:
    """Normalize a validated location payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return LocationTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_battery_snapshot(
    buoy_id: str,
    reading_data: dict,
) -> BatteryTelemetrySnapshot:
    """Normalize a validated battery payload into a domain snapshot."""
    return BatteryTelemetrySnapshot(buoy_id=buoy_id, **reading_data)


def empty_accepted_reading_counts() -> dict[TelemetryResultFamily, int]:
    """Return stable zero counters for every supported telemetry family."""
    return {family: 0 for family in TELEMETRY_FAMILIES}
