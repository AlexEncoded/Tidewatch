"""HTTP routes for system health and observability endpoints."""

import logging

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from ..system_dependencies import (
    get_database_health_reader,
    get_metrics_scraper,
    get_maintenance_notification_queue_metrics_publisher,
    get_maintenance_notification_queue_metrics_reader,
    get_telemetry_queue_metrics_reader,
    get_telemetry_queue_metrics_publisher,
)
from ....application.system.ports import DatabaseHealthReader, MetricsScraper
from ....application.system.health import check_database_health
from ....application.telemetry.ports import (
    TelemetryQueueMetricsUnavailable,
    TelemetryQueueMetricsPublisher,
    TelemetryQueueMetricsReader,
)
from ....application.telemetry.queue_metrics import refresh_telemetry_queue_metrics
from ....application.maintenance.notification_queue_metrics import (
    refresh_maintenance_notification_queue_metrics,
)
from ....application.maintenance.notification_ports import (
    MaintenanceNotificationQueueMetricsPublisher,
    MaintenanceNotificationQueueMetricsReader,
    MaintenanceNotificationQueueMetricsUnavailable,
)


router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/health", tags=["system"])
def health(
    reader: DatabaseHealthReader = Depends(get_database_health_reader),
) -> dict[str, str]:
    check_database_health(reader)
    return {"status": "ok"}


@router.get("/metrics", include_in_schema=False)
def metrics(
    reader: TelemetryQueueMetricsReader = Depends(get_telemetry_queue_metrics_reader),
    publisher: TelemetryQueueMetricsPublisher = Depends(
        get_telemetry_queue_metrics_publisher
    ),
    maintenance_reader: MaintenanceNotificationQueueMetricsReader = Depends(
        get_maintenance_notification_queue_metrics_reader
    ),
    maintenance_publisher: MaintenanceNotificationQueueMetricsPublisher = Depends(
        get_maintenance_notification_queue_metrics_publisher
    ),
    scraper: MetricsScraper = Depends(get_metrics_scraper),
) -> Response:
    try:
        refresh_telemetry_queue_metrics(reader, publisher)
    except TelemetryQueueMetricsUnavailable:
        logger.exception("telemetry_queue_metrics_refresh_failed")
    try:
        refresh_maintenance_notification_queue_metrics(
            maintenance_reader, maintenance_publisher
        )
    except MaintenanceNotificationQueueMetricsUnavailable:
        logger.exception("maintenance_notification_queue_metrics_refresh_failed")
    return Response(
        content=scraper.render(),
        headers={"Content-Type": scraper.content_type},
    )
