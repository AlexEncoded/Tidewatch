"""Composition helpers for durable telemetry ingestion."""

from sqlalchemy.orm import Session

from ..adapters.postgres.fleet.buoy_location_repository import BuoyLocationRepository
from ..adapters.postgres.fleet.buoy_registry_repository import BuoyRegistryRepository
from ..adapters.postgres.fleet.device_repository import DeviceRepository
from ..adapters.postgres.sensors.battery_repository import BatteryRepository
from ..adapters.postgres.sensors.sensor_telemetry_repositories import (
    SensorTelemetryRepositories,
)
from ..adapters.postgres.telemetry.telemetry_ingestion import TelemetryIngestionRepository


def compose_telemetry_ingestion_gateway(db: Session) -> TelemetryIngestionRepository:
    """Connect telemetry ports to PostgreSQL adapters at the composition boundary."""
    buoy_activity = BuoyRegistryRepository(db)
    return TelemetryIngestionRepository(
        sensors=SensorTelemetryRepositories(db, buoy_activity),
        battery=BatteryRepository(db, buoy_activity, DeviceRepository(db)),
        locations=BuoyLocationRepository(db),
        buoy_activity=buoy_activity,
    )
