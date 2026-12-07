"""Application helpers for normalising incoming telemetry batches."""

from functools import wraps
from inspect import signature
from typing import Callable, ParamSpec, TypeVar, cast

from .ports import TelemetryBatchUnitOfWork
from ...domain.shared.battery import BatteryTelemetrySnapshot
from ...domain.shared.location import LocationTelemetrySnapshot
from ...domain.sensors.imu import ImuTelemetrySnapshot
from ...domain.sensors.underwater_acoustic import UnderwaterAcousticTelemetrySnapshot
from ...domain.sensors.acoustic_altimeter import AcousticAltimeterTelemetrySnapshot
from ...domain.sensors.atmospheric_pressure import AtmosphericPressureTelemetrySnapshot
from ...domain.sensors.air_temperature import AirTemperatureTelemetrySnapshot
from ...domain.sensors.humidity import HumidityTelemetrySnapshot
from ...domain.sensors.rainfall import RainfallTelemetrySnapshot
from ...domain.sensors.chlorophyll_a import ChlorophyllATelemetrySnapshot
from ...domain.sensors.conductivity import ConductivityTelemetrySnapshot
from ...domain.sensors.ph import PHTelemetrySnapshot
from ...domain.sensors.dissolved_oxygen import DissolvedOxygenTelemetrySnapshot
from ...domain.sensors.turbidity import TurbidityTelemetrySnapshot
from ...domain.sensors.salinity import SalinityTelemetrySnapshot
from ...domain.sensors.marine_current import MarineCurrentTelemetrySnapshot
from ...domain.sensors.wind import WindTelemetrySnapshot
from ...domain.sensors.ambient_light import AmbientLightTelemetrySnapshot

from ...domain.sensors.pressure import PressureTelemetrySnapshot
from ...domain.sensors.temperature import TemperatureTelemetrySnapshot
from ...domain.shared.telemetry_family import (
    TELEMETRY_RESULT_FAMILIES,
    TelemetryResultFamily,
)
from ...domain.telemetry.provenance import resolve_telemetry_device_id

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


def with_device_provenance(
    reading_data: dict,
    batch_device_id: str | None,
) -> dict:
    """Return a copy with the batch device when no owner is explicit."""
    normalized = dict(reading_data)
    normalized["device_id"] = resolve_telemetry_device_id(
        normalized.get("device_id"), batch_device_id
    )
    return normalized


def build_location_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> LocationTelemetrySnapshot:
    """Normalize a validated location payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return LocationTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_temperature_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> TemperatureTelemetrySnapshot:
    """Normalize a validated temperature payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return TemperatureTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_pressure_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> PressureTelemetrySnapshot:
    """Normalize a validated pressure payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return PressureTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_salinity_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> SalinityTelemetrySnapshot:
    """Normalize a validated salinity payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return SalinityTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_imu_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> ImuTelemetrySnapshot:
    """Normalize a validated IMU payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return ImuTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_ambient_light_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> AmbientLightTelemetrySnapshot:
    """Normalize a validated ambient-light payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return AmbientLightTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_wind_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> WindTelemetrySnapshot:
    """Normalize a validated wind payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return WindTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_marine_current_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> MarineCurrentTelemetrySnapshot:
    """Normalize a validated marine-current payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return MarineCurrentTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_turbidity_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> TurbidityTelemetrySnapshot:
    """Normalize a validated turbidity payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return TurbidityTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_dissolved_oxygen_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> DissolvedOxygenTelemetrySnapshot:
    """Normalize a validated dissolved-oxygen payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return DissolvedOxygenTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_ph_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> PHTelemetrySnapshot:
    """Normalize a validated pH payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return PHTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_conductivity_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> ConductivityTelemetrySnapshot:
    """Normalize a validated conductivity payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return ConductivityTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_chlorophyll_a_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> ChlorophyllATelemetrySnapshot:
    """Normalize a validated chlorophyll-a payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return ChlorophyllATelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_rainfall_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> RainfallTelemetrySnapshot:
    """Normalize a validated rainfall payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return RainfallTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_humidity_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> HumidityTelemetrySnapshot:
    """Normalize a validated humidity payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return HumidityTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_air_temperature_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> AirTemperatureTelemetrySnapshot:
    """Normalize a validated air-temperature payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return AirTemperatureTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_atmospheric_pressure_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> AtmosphericPressureTelemetrySnapshot:
    """Normalize a validated atmospheric-pressure payload into a snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return AtmosphericPressureTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_acoustic_altimeter_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> AcousticAltimeterTelemetrySnapshot:
    """Normalize a validated altimeter payload into a domain snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return AcousticAltimeterTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_underwater_acoustic_snapshot(
    buoy_id: str,
    reading_data: dict,
    batch_device_id: str | None,
) -> UnderwaterAcousticTelemetrySnapshot:
    """Normalize a validated underwater-acoustic payload into a snapshot."""
    normalized = with_device_provenance(reading_data, batch_device_id)
    return UnderwaterAcousticTelemetrySnapshot(buoy_id=buoy_id, **normalized)


def build_battery_snapshot(
    buoy_id: str,
    reading_data: dict,
) -> BatteryTelemetrySnapshot:
    """Normalize a validated battery payload into a domain snapshot."""
    return BatteryTelemetrySnapshot(buoy_id=buoy_id, **reading_data)


def empty_accepted_reading_counts() -> dict[TelemetryResultFamily, int]:
    """Return stable zero counters for every supported telemetry family."""
    return {family: 0 for family in TELEMETRY_FAMILIES}
