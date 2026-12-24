"""Telemetry HTTP dependency providers."""

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..opentelemetry.tracing import current_trace_context
from ...application.telemetry.ports import (
    TelemetryBatchCollaborators,
    TelemetryBatchUnitOfWork,
    TelemetryIngestionGateway,
)
from ...application.shared.metrics import TelemetryMetrics
from ..postgres.shared.database import get_db
from ..postgres.telemetry.telemetry_ingestion import TelemetryIngestionRepository
from ..postgres.telemetry.telemetry_jobs import TelemetryIngestionJobRepository
from ..postgres.telemetry.telemetry_unit_of_work import SQLAlchemyTelemetryBatchUnitOfWork
from ..prometheus.telemetry_metrics import PrometheusTelemetryMetrics


def get_telemetry_batch_collaborators(
    request: Request,
) -> TelemetryBatchCollaborators:
    """Read batch collaborators assembled by the API composition root."""
    return request.app.state.telemetry_batch_collaborators

def get_telemetry_ingestion_gateway(
    db: Session = Depends(get_db),
) -> TelemetryIngestionGateway:
    """Compose batch telemetry writes with the SQL repository adapter."""
    return TelemetryIngestionRepository(db)


def get_telemetry_batch_unit_of_work(
    db: Session = Depends(get_db),
) -> TelemetryBatchUnitOfWork:
    """Compose the telemetry transaction port with its SQL adapter."""
    return SQLAlchemyTelemetryBatchUnitOfWork(db)


def get_telemetry_metrics() -> TelemetryMetrics:
    """Compose the telemetry metrics port with Prometheus instruments."""
    return PrometheusTelemetryMetrics()


def get_telemetry_trace_context() -> dict[str, str] | None:
    """Capture the active W3C context for a durable telemetry job."""
    return current_trace_context()


def get_telemetry_ingestion_job_repository(
    db: Session = Depends(get_db),
) -> TelemetryIngestionJobRepository:
    """Provide the durable telemetry-job repository for HTTP operations."""
    return TelemetryIngestionJobRepository(db)
