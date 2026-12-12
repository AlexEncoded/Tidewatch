"""Refresh metrics for the durable maintenance notification queue."""

from .notification_ports import (
    MaintenanceNotificationQueueMetricsPublisher,
    MaintenanceNotificationQueueMetricsReader,
    MaintenanceNotificationQueueMetricsUnavailable,
)


def refresh_maintenance_notification_queue_metrics(
    reader: MaintenanceNotificationQueueMetricsReader,
    publisher: MaintenanceNotificationQueueMetricsPublisher,
) -> None:
    """Read and publish the queue snapshot, recording collection failures."""
    try:
        publisher.publish_snapshot(reader.observability_snapshot())
    except MaintenanceNotificationQueueMetricsUnavailable:
        publisher.record_collection_failure()
        raise
