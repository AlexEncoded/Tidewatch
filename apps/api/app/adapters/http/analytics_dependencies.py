"""Analytics HTTP dependency providers."""

from fastapi import Depends
from sqlalchemy.orm import Session
from ...application.analytics.ports import (
    BatteryAnalysisReader,
    PressureAnalysisReader,
    TemperatureAnalysisReader,
    WaveAnalysisMetrics,
    WaveAnalysisReader,
)
from ..postgres.sensors.battery_repository import BatteryRepository
from ..postgres.sensors.pressure_repository import PressureRepository
from ..postgres.sensors.temperature_repository import TemperatureRepository
from ..postgres.fleet.buoy_location_repository import BuoyLocationRepository
from ..postgres.fleet.buoy_registry_repository import BuoyRegistryRepository
from ..postgres.fleet.device_repository import DeviceRepository
from ..postgres.sensors.imu_repository import ImuRepository
from ..postgres.analytics.wave_analysis import WaveAnalysisRepository
from ..postgres.shared.database import get_db
from ..prometheus.wave_analysis import PrometheusWaveAnalysisMetrics


def get_battery_analysis_reader(
    db: Session = Depends(get_db),
) -> BatteryAnalysisReader:
    """Compose historical battery analysis with its SQL telemetry adapter."""
    return BatteryRepository(
        db, BuoyRegistryRepository(db), DeviceRepository(db)
    )


def get_pressure_analysis_reader(
    db: Session = Depends(get_db),
) -> PressureAnalysisReader:
    """Compose pressure analysis with its SQL telemetry adapter."""
    return PressureRepository(db, BuoyRegistryRepository(db))


def get_wave_analysis_reader(
    db: Session = Depends(get_db),
) -> WaveAnalysisReader:
    """Compose wave analysis from focused IMU and location adapters."""
    buoy_activity = BuoyRegistryRepository(db)
    return WaveAnalysisRepository(
        ImuRepository(db, buoy_activity),
        BuoyLocationRepository(db),
        buoy_activity,
    )


def get_wave_analysis_metrics() -> WaveAnalysisMetrics:
    """Compose wave-analysis metrics with the Prometheus adapter."""
    return PrometheusWaveAnalysisMetrics()


def get_temperature_analysis_reader(
    db: Session = Depends(get_db),
) -> TemperatureAnalysisReader:
    """Compose temperature analysis with its SQL telemetry adapter."""
    return TemperatureRepository(db, BuoyRegistryRepository(db))
