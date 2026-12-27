"""HTTP dependency providers for cross-context operational queries."""

from fastapi import Depends
from sqlalchemy.orm import Session

from ..postgres.fleet.buoy_registry_repository import BuoyRegistryRepository
from ..postgres.sensors.sensor_telemetry_repositories import SensorTelemetryRepositories
from ...application.telemetry.quality_ports import QualitySummaryReader
from ..postgres.shared.database import get_db
from ..postgres.telemetry.quality_summary_repository import QualitySummaryRepository


def get_quality_summary_reader(
    db: Session = Depends(get_db),
) -> QualitySummaryReader:
    """Compose the quality-summary input port with its SQL adapter."""
    registry = BuoyRegistryRepository(db)
    sensor_telemetry = SensorTelemetryRepositories(db, registry)
    return QualitySummaryRepository(registry, sensor_telemetry)
