"""Operations HTTP dependency providers."""

from fastapi import Depends, Request
from sqlalchemy.orm import Session
from ...application.maintenance.alert_ports import (
    TemperatureAlertStore,
    TemperatureAlertsReader,
)
from ...application.maintenance.notification_ports import MaintenanceNotificationJobStore
from ...application.maintenance.ports import (
    MaintenanceBatteryHealthEvaluator,
    MaintenanceDeviceHealthEvaluator,
    MaintenanceMetrics,
    MaintenanceEvaluators,
    MaintenanceMovementEstimator,
    MaintenanceReader,
    MaintenanceSensorHealthEvaluator,
)
from ...application.telemetry.quality_ports import QualitySummaryReader
from ..opentelemetry.tracing import current_trace_context
from ..postgres.maintenance.maintenance_notification_job_repository import (
    MaintenanceNotificationJobRepository,
)
from ..postgres.maintenance.maintenance_repository import MaintenanceRepository
from ..postgres.maintenance.temperature_alert_repository import (
    TemperatureAlertRepository,
)
from ..postgres.shared.database import get_db
from ..postgres.telemetry.quality_summary_repository import QualitySummaryRepository
from ..prometheus.maintenance_metrics import PrometheusMaintenanceMetrics

def get_maintenance_evaluators(request: Request) -> MaintenanceEvaluators:
    """Read the typed evaluator set installed by the composition root."""
    return request.app.state.maintenance_evaluators


def get_quality_summary_reader(
    db: Session = Depends(get_db),
) -> QualitySummaryReader:
    """Compose the quality-summary input port with its SQL adapter."""
    return QualitySummaryRepository(db)


def get_maintenance_reader(
    db: Session = Depends(get_db),
) -> MaintenanceReader:
    """Compose fleet maintenance queries with the SQL repository adapter."""
    return MaintenanceRepository(db)


def get_temperature_alerts_reader(
    db: Session = Depends(get_db),
) -> TemperatureAlertsReader:
    """Compose fleet temperature-alert queries with the alert adapter."""
    return TemperatureAlertRepository(db)


def get_temperature_alert_store(
    db: Session = Depends(get_db),
) -> TemperatureAlertStore:
    """Compose temperature-alert use cases with the alert persistence adapter."""
    return TemperatureAlertRepository(db)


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
