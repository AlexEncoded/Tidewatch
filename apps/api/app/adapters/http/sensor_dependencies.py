"""Sensors HTTP dependency providers."""

from fastapi import Depends
from sqlalchemy.orm import Session
from ...application.sensors.battery_ports import BatteryMetrics, BatteryTelemetryReader
from ...application.sensors.sensor_health_ports import (
    SensorHealthCheckGateway,
    SensorHealthMetrics,
    SensorHealthReader,
)
from ...application.sensors.ambient_light_ports import AmbientLightTelemetryGateway
from ...application.sensors.motion_ports import ImuTelemetryGateway
from ...application.sensors.flow_ports import MarineCurrentTelemetryGateway, WindTelemetryGateway
from ...application.sensors.marine_water_ports import (
    PressureTelemetryGateway,
    SalinityTelemetryGateway,
    TemperatureTelemetryGateway,
)
from ...application.sensors.acoustic_sensor_ports import (
    AcousticAltimeterTelemetryGateway,
    UnderwaterAcousticTelemetryGateway,
)
from ...application.sensors.weather_ports import (
    AirTemperatureTelemetryGateway,
    AtmosphericPressureTelemetryGateway,
    HumidityTelemetryGateway,
    RainfallTelemetryGateway,
)
from ...application.sensors.water_quality_ports import (
    ChlorophyllATelemetryGateway,
    ConductivityTelemetryGateway,
    DissolvedOxygenTelemetryGateway,
    PHTelemetryGateway,
    TurbidityTelemetryGateway,
)
from ..postgres.shared.database import get_db
from ..postgres.fleet.buoy_registry_repository import BuoyRegistryRepository
from ..postgres.fleet.device_repository import DeviceRepository
from ..postgres.sensors.temperature_repository import TemperatureRepository
from ..postgres.sensors.pressure_repository import PressureRepository
from ..postgres.sensors.salinity_repository import SalinityRepository
from ..postgres.sensors.imu_repository import ImuRepository
from ..postgres.sensors.ambient_light_repository import AmbientLightRepository
from ..postgres.sensors.wind_repository import WindRepository
from ..postgres.sensors.marine_current_repository import MarineCurrentRepository
from ..postgres.sensors.turbidity_repository import TurbidityRepository
from ..postgres.sensors.dissolved_oxygen_repository import DissolvedOxygenRepository
from ..postgres.sensors.ph_repository import PHRepository
from ..postgres.sensors.conductivity_repository import ConductivityRepository
from ..postgres.sensors.chlorophyll_a_repository import ChlorophyllARepository
from ..postgres.sensors.rainfall_repository import RainfallRepository
from ..postgres.sensors.humidity_repository import HumidityRepository
from ..postgres.sensors.air_temperature_repository import AirTemperatureRepository
from ..postgres.sensors.atmospheric_pressure_repository import AtmosphericPressureRepository
from ..postgres.sensors.acoustic_altimeter_repository import AcousticAltimeterRepository
from ..postgres.sensors.underwater_acoustic_repository import UnderwaterAcousticRepository
from ..postgres.sensors.battery_repository import BatteryRepository
from ..postgres.sensors.sensor_health_repository import SensorHealthRepository
from ..prometheus.battery_metrics import PrometheusBatteryMetrics
from ..prometheus.sensor_health_metrics import PrometheusSensorHealthMetrics



def get_sensor_health_reader(
    db: Session = Depends(get_db),
) -> SensorHealthReader:
    """Compose redundant sensor-health queries with the SQL adapter."""
    return SensorHealthRepository(db, BuoyRegistryRepository(db))


def get_sensor_health_metrics() -> SensorHealthMetrics:
    """Compose sensor-health observability with its Prometheus adapter."""
    return PrometheusSensorHealthMetrics()


def get_sensor_health_check_gateway(
    db: Session = Depends(get_db),
) -> SensorHealthCheckGateway:
    """Compose sensor-health evaluation and persistence with the SQL adapter."""
    return SensorHealthRepository(db, BuoyRegistryRepository(db))


def get_battery_telemetry_reader(
    db: Session = Depends(get_db),
) -> BatteryTelemetryReader:
    """Compose battery telemetry operations with the SQL repository adapter."""
    return BatteryRepository(
        db, BuoyRegistryRepository(db), DeviceRepository(db)
    )


def get_battery_metrics() -> BatteryMetrics:
    """Compose battery observability with its Prometheus adapter."""
    return PrometheusBatteryMetrics()


def get_temperature_telemetry_gateway(
    db: Session = Depends(get_db),
) -> TemperatureTelemetryGateway:
    """Compose temperature telemetry reads and writes with its SQL adapter."""
    return TemperatureRepository(db, BuoyRegistryRepository(db))


def get_pressure_telemetry_gateway(
    db: Session = Depends(get_db),
) -> PressureTelemetryGateway:
    """Compose pressure telemetry reads and writes with its SQL adapter."""
    return PressureRepository(db, BuoyRegistryRepository(db))


def get_salinity_telemetry_gateway(
    db: Session = Depends(get_db),
) -> SalinityTelemetryGateway:
    """Compose salinity telemetry reads and writes with its SQL adapter."""
    return SalinityRepository(db, BuoyRegistryRepository(db))


def get_imu_telemetry_gateway(
    db: Session = Depends(get_db),
) -> ImuTelemetryGateway:
    """Compose IMU telemetry reads and writes with its SQL adapter."""
    return ImuRepository(db, BuoyRegistryRepository(db))


def get_ambient_light_telemetry_gateway(
    db: Session = Depends(get_db),
) -> AmbientLightTelemetryGateway:
    """Compose ambient-light reads and writes with their SQL adapter."""
    return AmbientLightRepository(db, BuoyRegistryRepository(db))


def get_wind_telemetry_gateway(
    db: Session = Depends(get_db),
) -> WindTelemetryGateway:
    """Compose wind telemetry reads and writes with its SQL adapter."""
    return WindRepository(db, BuoyRegistryRepository(db))


def get_marine_current_telemetry_gateway(
    db: Session = Depends(get_db),
) -> MarineCurrentTelemetryGateway:
    """Compose marine-current telemetry operations with its SQL adapter."""
    return MarineCurrentRepository(db, BuoyRegistryRepository(db))


def get_turbidity_telemetry_gateway(
    db: Session = Depends(get_db),
) -> TurbidityTelemetryGateway:
    """Compose turbidity telemetry operations with its SQL adapter."""
    return TurbidityRepository(db, BuoyRegistryRepository(db))


def get_dissolved_oxygen_telemetry_gateway(
    db: Session = Depends(get_db),
) -> DissolvedOxygenTelemetryGateway:
    """Compose dissolved-oxygen telemetry operations with its SQL adapter."""
    return DissolvedOxygenRepository(db, BuoyRegistryRepository(db))


def get_ph_telemetry_gateway(
    db: Session = Depends(get_db),
) -> PHTelemetryGateway:
    """Compose pH telemetry operations with their SQL adapter."""
    return PHRepository(db, BuoyRegistryRepository(db))


def get_conductivity_telemetry_gateway(
    db: Session = Depends(get_db),
) -> ConductivityTelemetryGateway:
    """Compose conductivity telemetry operations with the SQL adapter."""
    return ConductivityRepository(db, BuoyRegistryRepository(db))


def get_chlorophyll_a_telemetry_gateway(
    db: Session = Depends(get_db),
) -> ChlorophyllATelemetryGateway:
    """Compose chlorophyll-a telemetry operations with the SQL adapter."""
    return ChlorophyllARepository(db, BuoyRegistryRepository(db))


def get_rainfall_telemetry_gateway(
    db: Session = Depends(get_db),
) -> RainfallTelemetryGateway:
    """Compose rainfall telemetry operations with the SQL adapter."""
    return RainfallRepository(db, BuoyRegistryRepository(db))


def get_humidity_telemetry_gateway(
    db: Session = Depends(get_db),
) -> HumidityTelemetryGateway:
    """Compose humidity telemetry operations with the SQL adapter."""
    return HumidityRepository(db, BuoyRegistryRepository(db))


def get_air_temperature_telemetry_gateway(
    db: Session = Depends(get_db),
) -> AirTemperatureTelemetryGateway:
    """Compose air-temperature telemetry operations with the SQL adapter."""
    return AirTemperatureRepository(db, BuoyRegistryRepository(db))


def get_atmospheric_pressure_telemetry_gateway(
    db: Session = Depends(get_db),
) -> AtmosphericPressureTelemetryGateway:
    """Compose atmospheric-pressure telemetry operations with the SQL adapter."""
    return AtmosphericPressureRepository(db, BuoyRegistryRepository(db))


def get_acoustic_altimeter_telemetry_gateway(
    db: Session = Depends(get_db),
) -> AcousticAltimeterTelemetryGateway:
    """Compose acoustic-altimeter telemetry operations with the SQL adapter."""
    return AcousticAltimeterRepository(db, BuoyRegistryRepository(db))


def get_underwater_acoustic_telemetry_gateway(
    db: Session = Depends(get_db),
) -> UnderwaterAcousticTelemetryGateway:
    """Compose underwater-acoustic telemetry operations with the SQL adapter."""
    return UnderwaterAcousticRepository(db, BuoyRegistryRepository(db))
