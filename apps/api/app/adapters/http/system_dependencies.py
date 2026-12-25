"""HTTP dependency providers for system health and observability routes."""

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ...application.system.ports import (
    DatabaseHealthReader,
    MetricsScraper,
    SystemMetricsRefresher,
)
from ...application.telemetry.ports import (
    TelemetryQueueMetricsPublisher,
    TelemetryQueueMetricsReader,
)
from ...application.maintenance.notification_ports import (
    MaintenanceNotificationQueueMetricsPublisher,
    MaintenanceNotificationQueueMetricsReader,
)
from ..postgres.shared.database import get_db
from ..postgres.maintenance.maintenance_notification_job_repository import (
    MaintenanceNotificationJobRepository,
)
from ..postgres.system.database_health import SQLDatabaseHealthReader
from ..postgres.telemetry.telemetry_jobs import TelemetryIngestionJobRepository
from ..prometheus.metrics_scraper import PrometheusMetricsScraper
from ..prometheus.telemetry_queue_metrics import PrometheusTelemetryQueueMetrics
from ..prometheus.maintenance_notification_queue_metrics import (
    PrometheusMaintenanceNotificationQueueMetrics,
)


def get_database_health_reader(
    db: Session = Depends(get_db),
) -> DatabaseHealthReader:
    """Compose database-health checks with the SQL adapter."""
    return SQLDatabaseHealthReader(db)


def get_metrics_scraper() -> MetricsScraper:
    """Compose process-metric export with the Prometheus adapter."""
    return PrometheusMetricsScraper()


def get_telemetry_queue_metrics_reader(
    db: Session = Depends(get_db),
) -> TelemetryQueueMetricsReader:
    """Provide queue state as a read-only observability port."""
    return TelemetryIngestionJobRepository(db)


def get_telemetry_queue_metrics_publisher() -> TelemetryQueueMetricsPublisher:
    """Compose telemetry queue observability with Prometheus instruments."""
    return PrometheusTelemetryQueueMetrics()


def get_maintenance_notification_queue_metrics_reader(
    db: Session = Depends(get_db),
) -> MaintenanceNotificationQueueMetricsReader:
    """Provide durable notification state through its observability port."""
    return MaintenanceNotificationJobRepository(db)


def get_maintenance_notification_queue_metrics_publisher(
) -> MaintenanceNotificationQueueMetricsPublisher:
    """Compose notification queue observability with Prometheus instruments."""
    return PrometheusMaintenanceNotificationQueueMetrics()


def get_system_metrics_refresher(
    request: Request,
    telemetry_reader: TelemetryQueueMetricsReader = Depends(
        get_telemetry_queue_metrics_reader
    ),
    telemetry_publisher: TelemetryQueueMetricsPublisher = Depends(
        get_telemetry_queue_metrics_publisher
    ),
    maintenance_reader: MaintenanceNotificationQueueMetricsReader = Depends(
        get_maintenance_notification_queue_metrics_reader
    ),
    maintenance_publisher: MaintenanceNotificationQueueMetricsPublisher = Depends(
        get_maintenance_notification_queue_metrics_publisher
    ),
) -> SystemMetricsRefresher:
    """Build the system refresher from queue ports and root-owned orchestration."""
    return request.app.state.system_metrics_refresher_factory(
        telemetry_reader,
        telemetry_publisher,
        maintenance_reader,
        maintenance_publisher,
    )
