"""Fleet HTTP dependency providers."""

from fastapi import Depends
from sqlalchemy.orm import Session

from ...application.fleet.device_ports import (
    DeviceHealthReader,
    DeviceListingReader,
    DeviceRegistry,
    DeviceStatusRegistry,
)
from ...application.fleet.ports import MovementAnalysisReader
from ...application.fleet.ports import (
    BuoyLocationHistoryReader,
    BuoyLocationUpdater,
    BuoyRegistrar,
    BuoyStatusRegistry,
    BuoySummaryReader,
    FleetLocationReader,
    FleetMetrics,
    StaleBuoyReader,
)
from ..postgres.fleet.buoy_activity_repository import BuoyActivityRepository
from ..postgres.fleet.buoy_location_repository import BuoyLocationRepository
from ..postgres.fleet.buoy_registry_repository import BuoyRegistryRepository
from ..postgres.fleet.buoy_summary_repository import BuoySummaryRepository
from ..postgres.shared.database import get_db
from ..postgres.fleet.device_repository import DeviceRepository
from ..postgres.sensors.acoustic_altimeter_repository import AcousticAltimeterRepository
from ..postgres.sensors.air_temperature_repository import AirTemperatureRepository
from ..postgres.sensors.ambient_light_repository import AmbientLightRepository
from ..postgres.sensors.atmospheric_pressure_repository import AtmosphericPressureRepository
from ..postgres.sensors.battery_repository import BatteryRepository
from ..postgres.sensors.chlorophyll_a_repository import ChlorophyllARepository
from ..postgres.sensors.conductivity_repository import ConductivityRepository
from ..postgres.sensors.dissolved_oxygen_repository import DissolvedOxygenRepository
from ..postgres.sensors.humidity_repository import HumidityRepository
from ..postgres.sensors.imu_repository import ImuRepository
from ..postgres.sensors.marine_current_repository import MarineCurrentRepository
from ..postgres.sensors.ph_repository import PHRepository
from ..postgres.sensors.pressure_repository import PressureRepository
from ..postgres.sensors.rainfall_repository import RainfallRepository
from ..postgres.sensors.salinity_repository import SalinityRepository
from ..postgres.sensors.temperature_repository import TemperatureRepository
from ..postgres.sensors.turbidity_repository import TurbidityRepository
from ..postgres.sensors.underwater_acoustic_repository import UnderwaterAcousticRepository
from ..postgres.sensors.wind_repository import WindRepository
from ..prometheus.fleet_metrics import PrometheusFleetMetrics


def get_buoy_summary_reader(db: Session = Depends(get_db)) -> BuoySummaryReader:
    """Compose fleet overview queries from buoy and telemetry adapters."""
    registry = BuoyRegistryRepository(db)
    devices = DeviceRepository(db)
    battery = BatteryRepository(db, registry, devices)
    telemetry_readers = {
        "temperature": TemperatureRepository(db, registry).latest_temperature,
        "pressure": PressureRepository(db, registry).latest_pressure,
        "salinity": SalinityRepository(db, registry).latest_salinity,
        "imu": ImuRepository(db, registry).latest_imu,
        "ambient_light": AmbientLightRepository(db, registry).latest_ambient_light,
        "wind": WindRepository(db, registry).latest_wind,
        "marine_current": MarineCurrentRepository(db, registry).latest_marine_current,
        "turbidity": TurbidityRepository(db, registry).latest_turbidity,
        "dissolved_oxygen": DissolvedOxygenRepository(db, registry).latest_dissolved_oxygen,
        "ph": PHRepository(db, registry).latest_ph,
        "conductivity": ConductivityRepository(db, registry).latest_conductivity,
        "chlorophyll_a": ChlorophyllARepository(db, registry).latest_chlorophyll_a,
        "rainfall": RainfallRepository(db, registry).latest_rainfall,
        "humidity": HumidityRepository(db, registry).latest_humidity,
        "air_temperature": AirTemperatureRepository(db, registry).latest_air_temperature,
        "atmospheric_pressure": AtmosphericPressureRepository(db, registry).latest_atmospheric_pressure,
        "acoustic_altimeter": AcousticAltimeterRepository(db, registry).latest_acoustic_altimeter,
        "underwater_acoustic": UnderwaterAcousticRepository(db, registry).latest_underwater_acoustic,
    }
    return BuoySummaryRepository(
        registry=registry,
        telemetry_readers=telemetry_readers,
        battery_reader=lambda buoy_id, channel: battery.latest_battery(
            buoy_id, device_id=channel
        ),
    )


def get_fleet_location_reader(db: Session = Depends(get_db)) -> FleetLocationReader:
    """Compose fleet-location queries with the location persistence adapter."""
    return BuoyLocationRepository(db)


def get_movement_analysis_reader(db: Session = Depends(get_db)) -> MovementAnalysisReader:
    """Compose movement analysis with the location persistence adapter."""
    return BuoyLocationRepository(db)


def get_buoy_location_history_reader(
    db: Session = Depends(get_db),
) -> BuoyLocationHistoryReader:
    """Compose buoy location-history queries with the location adapter."""
    return BuoyLocationRepository(db)


def get_stale_buoy_reader(db: Session = Depends(get_db)) -> StaleBuoyReader:
    """Compose stale-buoy evaluation with the fleet activity adapter."""
    return BuoyActivityRepository(db)


def get_buoy_status_registry(db: Session = Depends(get_db)) -> BuoyStatusRegistry:
    """Compose buoy status updates with the fleet registry adapter."""
    return BuoyRegistryRepository(db)


def get_buoy_location_updater(db: Session = Depends(get_db)) -> BuoyLocationUpdater:
    """Compose buoy location writes with the location persistence adapter."""
    return BuoyLocationRepository(db)


def get_buoy_registrar(db: Session = Depends(get_db)) -> BuoyRegistrar:
    """Compose buoy registration with the fleet registry adapter."""
    return BuoyRegistryRepository(db)


def get_fleet_metrics() -> FleetMetrics:
    """Compose fleet observability with its Prometheus adapter."""
    return PrometheusFleetMetrics()


def get_device_registry(db: Session = Depends(get_db)) -> DeviceRegistry:
    """Compose device registration with the SQL repository adapter."""
    return DeviceRepository(db)


def get_device_listing_reader(db: Session = Depends(get_db)) -> DeviceListingReader:
    """Compose device listing with the SQL repository adapter."""
    return DeviceRepository(db)


def get_device_health_reader(db: Session = Depends(get_db)) -> DeviceHealthReader:
    """Compose device health queries with the SQL repository adapter."""
    return DeviceRepository(db)


def get_device_status_registry(db: Session = Depends(get_db)) -> DeviceStatusRegistry:
    """Compose device status changes with the SQL repository adapter."""
    return DeviceRepository(db)
