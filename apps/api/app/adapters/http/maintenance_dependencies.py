"""Maintenance HTTP dependency providers."""

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ...application.maintenance.alert_ports import (
    TemperatureAlertAnalyzer,
    TemperatureAlertStore,
    TemperatureAlertsReader,
)
from ...application.maintenance.notification_ports import MaintenanceNotificationJobStore
from ...application.maintenance.ports import (
    MaintenanceBatteryHealthEvaluator,
    MaintenanceDeviceHealthEvaluator,
    MaintenanceEvaluators,
    MaintenanceMetrics,
    MaintenanceMovementEstimator,
    MaintenanceReader,
    MaintenanceSensorHealthEvaluator,
)
from ..opentelemetry.tracing import current_trace_context
from ..postgres.maintenance.maintenance_notification_job_repository import (
    MaintenanceNotificationJobRepository,
)
from ..postgres.maintenance.maintenance_repository import MaintenanceRepository
from ..postgres.fleet.buoy_location_repository import BuoyLocationRepository
from ..postgres.fleet.buoy_registry_repository import BuoyRegistryRepository
from ..postgres.fleet.device_repository import DeviceRepository
from ..postgres.sensors.battery_repository import BatteryRepository
from ..postgres.sensors.sensor_health_repository import SensorHealthRepository
from ..postgres.sensors.temperature_repository import TemperatureRepository
from ..postgres.maintenance.temperature_alert_repository import (
    TemperatureAlertRepository,
)
from ..postgres.shared.database import get_db
from ..prometheus.maintenance_metrics import PrometheusMaintenanceMetrics


def get_maintenance_evaluators(request: Request) -> MaintenanceEvaluators:
    """Read the typed evaluator set installed by the composition root."""
    return request.app.state.maintenance_evaluators


def get_temperature_alert_analyzer(request: Request) -> TemperatureAlertAnalyzer:
    """Read the analyzer composed by the application root for maintenance."""
    return request.app.state.temperature_alert_analyzer


def get_maintenance_reader(
    db: Session = Depends(get_db),
) -> MaintenanceReader:
    """Compose fleet maintenance queries with the SQL repository adapter."""
    registry = BuoyRegistryRepository(db)
    devices = DeviceRepository(db)
    return MaintenanceRepository(
        registry=registry,
        sensor_health=SensorHealthRepository(db, registry),
        locations=BuoyLocationRepository(db),
        battery=BatteryRepository(db, registry, devices),
        devices=devices,
    )


def get_temperature_alerts_reader(
    db: Session = Depends(get_db),
) -> TemperatureAlertsReader:
    """Compose temperature-alert queries with the alert adapter."""
    return _temperature_alert_repository(db)


def get_temperature_alert_store(
    db: Session = Depends(get_db),
) -> TemperatureAlertStore:
    """Compose temperature-alert use cases with the alert persistence adapter."""
    return _temperature_alert_repository(db)


def _temperature_alert_repository(db: Session) -> TemperatureAlertRepository:
    registry = BuoyRegistryRepository(db)
    return TemperatureAlertRepository(
        db,
        temperature_reader=TemperatureRepository(db, registry),
        buoy_identity_reader=registry,
    )


def get_maintenance_metrics() -> MaintenanceMetrics:
    """Compose maintenance metrics with the Prometheus adapter."""
    return PrometheusMaintenanceMetrics()


def get_maintenance_notification_job_store(
    db: Session = Depends(get_db),
) -> MaintenanceNotificationJobStore:
    """Compose durable notification job storage with its SQL adapter."""
    return MaintenanceNotificationJobRepository(db)


def get_maintenance_notification_trace_context() -> dict[str, str] | None:
    """Capture the active W3C context for a durable notification job."""
    return current_trace_context()
