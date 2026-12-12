"""Operations HTTP dependency providers."""

from fastapi import Depends
from sqlalchemy.orm import Session
from ...application.maintenance.ports import MaintenanceMetrics, MaintenanceReader
from ...application.maintenance.notification_ports import MaintenanceNotificationJobStore
from ...application.telemetry.quality_ports import QualitySummaryReader
from ..postgres.shared.database import get_db
from ..postgres.telemetry.quality_summary_repository import QualitySummaryRepository
from ..postgres.maintenance.maintenance_notification_job_repository import (
    MaintenanceNotificationJobRepository,
)
from ..prometheus.maintenance_metrics import PrometheusMaintenanceMetrics
from ..postgres.maintenance.maintenance_repository import MaintenanceRepository
from ..opentelemetry.tracing import current_trace_context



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
