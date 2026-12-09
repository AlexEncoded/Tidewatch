"""Sensor-owned construction of validated telemetry snapshots."""

from collections.abc import Mapping
from typing import cast

from ...domain.shared.sensor_family import SensorFamily
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from ...domain.sensors.acoustic_altimeter import AcousticAltimeterTelemetrySnapshot
from ...domain.sensors.air_temperature import AirTemperatureTelemetrySnapshot
from ...domain.sensors.ambient_light import AmbientLightTelemetrySnapshot
from ...domain.sensors.atmospheric_pressure import AtmosphericPressureTelemetrySnapshot
from ...domain.sensors.chlorophyll_a import ChlorophyllATelemetrySnapshot
from ...domain.sensors.conductivity import ConductivityTelemetrySnapshot
from ...domain.sensors.dissolved_oxygen import DissolvedOxygenTelemetrySnapshot
from ...domain.sensors.humidity import HumidityTelemetrySnapshot
from ...domain.sensors.imu import ImuTelemetrySnapshot
from ...domain.sensors.marine_current import MarineCurrentTelemetrySnapshot
from ...domain.sensors.ph import PHTelemetrySnapshot
from ...domain.sensors.pressure import PressureTelemetrySnapshot
from ...domain.sensors.rainfall import RainfallTelemetrySnapshot
from ...domain.sensors.salinity import SalinityTelemetrySnapshot
from ...domain.sensors.temperature import TemperatureTelemetrySnapshot
from ...domain.sensors.turbidity import TurbidityTelemetrySnapshot
from ...domain.sensors.underwater_acoustic import UnderwaterAcousticTelemetrySnapshot
from ...domain.sensors.wind import WindTelemetrySnapshot
from ..shared.sensor_snapshot_factory import SensorTelemetrySnapshotFactory
from ..shared.telemetry_provenance import with_device_provenance

_SNAPSHOT_TYPES: dict[SensorFamily, type[SensorTelemetrySnapshot]] = {
    "imu": ImuTelemetrySnapshot,
    "wind": WindTelemetrySnapshot,
    "ambient_light": AmbientLightTelemetrySnapshot,
    "temperature": TemperatureTelemetrySnapshot,
    "pressure": PressureTelemetrySnapshot,
    "salinity": SalinityTelemetrySnapshot,
    "marine_current": MarineCurrentTelemetrySnapshot,
    "turbidity": TurbidityTelemetrySnapshot,
    "dissolved_oxygen": DissolvedOxygenTelemetrySnapshot,
    "ph": PHTelemetrySnapshot,
    "conductivity": ConductivityTelemetrySnapshot,
    "chlorophyll_a": ChlorophyllATelemetrySnapshot,
    "rainfall": RainfallTelemetrySnapshot,
    "humidity": HumidityTelemetrySnapshot,
    "air_temperature": AirTemperatureTelemetrySnapshot,
    "atmospheric_pressure": AtmosphericPressureTelemetrySnapshot,
    "acoustic_altimeter": AcousticAltimeterTelemetrySnapshot,
    "underwater_acoustic": UnderwaterAcousticTelemetrySnapshot,
}


def build_sensor_snapshot(
    family: SensorFamily,
    buoy_id: str,
    reading_data: Mapping[str, object],
    batch_device_id: str | None,
) -> SensorTelemetrySnapshot:
    """Build the sensor-owned snapshot while preserving device provenance."""
    try:
        snapshot_type = _SNAPSHOT_TYPES[family]
    except KeyError:
        raise ValueError(f"Unsupported sensor family {family!r}") from None
    normalized = with_device_provenance(dict(reading_data), batch_device_id)
    return snapshot_type(buoy_id=buoy_id, **normalized)


class DomainSensorTelemetrySnapshotFactory:
    """Application implementation that delegates invariants to sensor domains."""

    def build(
        self,
        family: SensorFamily,
        buoy_id: str,
        reading_data: Mapping[str, object],
        batch_device_id: str | None,
    ) -> SensorTelemetrySnapshot:
        return build_sensor_snapshot(family, buoy_id, reading_data, batch_device_id)


def build_temperature_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> TemperatureTelemetrySnapshot:
    return cast(
        TemperatureTelemetrySnapshot,
        build_sensor_snapshot("temperature", buoy_id, reading_data, batch_device_id),
    )


def build_pressure_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> PressureTelemetrySnapshot:
    return cast(
        PressureTelemetrySnapshot,
        build_sensor_snapshot("pressure", buoy_id, reading_data, batch_device_id),
    )


def build_salinity_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> SalinityTelemetrySnapshot:
    return cast(
        SalinityTelemetrySnapshot,
        build_sensor_snapshot("salinity", buoy_id, reading_data, batch_device_id),
    )


def build_imu_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> ImuTelemetrySnapshot:
    return cast(
        ImuTelemetrySnapshot,
        build_sensor_snapshot("imu", buoy_id, reading_data, batch_device_id),
    )


def build_ambient_light_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> AmbientLightTelemetrySnapshot:
    return cast(
        AmbientLightTelemetrySnapshot,
        build_sensor_snapshot("ambient_light", buoy_id, reading_data, batch_device_id),
    )


def build_wind_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> WindTelemetrySnapshot:
    return cast(
        WindTelemetrySnapshot,
        build_sensor_snapshot("wind", buoy_id, reading_data, batch_device_id),
    )


def build_marine_current_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> MarineCurrentTelemetrySnapshot:
    return cast(
        MarineCurrentTelemetrySnapshot,
        build_sensor_snapshot("marine_current", buoy_id, reading_data, batch_device_id),
    )


def build_turbidity_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> TurbidityTelemetrySnapshot:
    return cast(
        TurbidityTelemetrySnapshot,
        build_sensor_snapshot("turbidity", buoy_id, reading_data, batch_device_id),
    )


def build_dissolved_oxygen_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> DissolvedOxygenTelemetrySnapshot:
    return cast(
        DissolvedOxygenTelemetrySnapshot,
        build_sensor_snapshot("dissolved_oxygen", buoy_id, reading_data, batch_device_id),
    )


def build_ph_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> PHTelemetrySnapshot:
    return cast(
        PHTelemetrySnapshot,
        build_sensor_snapshot("ph", buoy_id, reading_data, batch_device_id),
    )


def build_conductivity_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> ConductivityTelemetrySnapshot:
    return cast(
        ConductivityTelemetrySnapshot,
        build_sensor_snapshot("conductivity", buoy_id, reading_data, batch_device_id),
    )


def build_chlorophyll_a_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> ChlorophyllATelemetrySnapshot:
    return cast(
        ChlorophyllATelemetrySnapshot,
        build_sensor_snapshot("chlorophyll_a", buoy_id, reading_data, batch_device_id),
    )


def build_rainfall_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> RainfallTelemetrySnapshot:
    return cast(
        RainfallTelemetrySnapshot,
        build_sensor_snapshot("rainfall", buoy_id, reading_data, batch_device_id),
    )


def build_humidity_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> HumidityTelemetrySnapshot:
    return cast(
        HumidityTelemetrySnapshot,
        build_sensor_snapshot("humidity", buoy_id, reading_data, batch_device_id),
    )


def build_air_temperature_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> AirTemperatureTelemetrySnapshot:
    return cast(
        AirTemperatureTelemetrySnapshot,
        build_sensor_snapshot("air_temperature", buoy_id, reading_data, batch_device_id),
    )


def build_atmospheric_pressure_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> AtmosphericPressureTelemetrySnapshot:
    return cast(
        AtmosphericPressureTelemetrySnapshot,
        build_sensor_snapshot("atmospheric_pressure", buoy_id, reading_data, batch_device_id),
    )


def build_acoustic_altimeter_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> AcousticAltimeterTelemetrySnapshot:
    return cast(
        AcousticAltimeterTelemetrySnapshot,
        build_sensor_snapshot("acoustic_altimeter", buoy_id, reading_data, batch_device_id),
    )


def build_underwater_acoustic_snapshot(
    buoy_id: str, reading_data: dict, batch_device_id: str | None
) -> UnderwaterAcousticTelemetrySnapshot:
    return cast(
        UnderwaterAcousticTelemetrySnapshot,
        build_sensor_snapshot("underwater_acoustic", buoy_id, reading_data, batch_device_id),
    )
