"""Prometheus adapter for durable maintenance notification queue metrics."""

from ...application.maintenance.notification_ports import (
    MaintenanceNotificationQueueMetricsPublisher,
)
from .instruments import (
    maintenance_notification_expired_leases,
    maintenance_notification_jobs,
    maintenance_notification_metrics_collection_success,
    maintenance_notification_oldest_pending_seconds,
    maintenance_notification_retried_jobs,
)


class PrometheusMaintenanceNotificationQueueMetrics(
    MaintenanceNotificationQueueMetricsPublisher
):
    """Publish bounded queue snapshots through Prometheus instruments."""

    def publish_snapshot(self, snapshot: dict[str, int | float]) -> None:
        for job_status in ("pending", "processing", "sent", "failed"):
            maintenance_notification_jobs.labels(status=job_status).set(
                snapshot[job_status]
            )
        maintenance_notification_retried_jobs.set(snapshot["retried_jobs"])
        maintenance_notification_oldest_pending_seconds.set(
            snapshot["oldest_pending_seconds"]
        )
        maintenance_notification_expired_leases.set(snapshot["expired_leases"])
        maintenance_notification_metrics_collection_success.set(1)

    def record_collection_failure(self) -> None:
        maintenance_notification_metrics_collection_success.set(0)
