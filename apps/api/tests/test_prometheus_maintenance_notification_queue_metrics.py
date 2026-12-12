from app.adapters.prometheus.instruments import (
    maintenance_notification_expired_leases,
    maintenance_notification_jobs,
    maintenance_notification_metrics_collection_success,
    maintenance_notification_oldest_pending_seconds,
    maintenance_notification_retried_jobs,
)
from app.adapters.prometheus.maintenance_notification_queue_metrics import (
    PrometheusMaintenanceNotificationQueueMetrics,
)


def test_prometheus_notification_queue_metrics_publish_snapshot_and_status():
    publisher = PrometheusMaintenanceNotificationQueueMetrics()
    statuses = ("pending", "processing", "sent", "failed")
    snapshot = {
        "pending": 1,
        "processing": 2,
        "sent": 3,
        "failed": 4,
        "retried_jobs": 5,
        "oldest_pending_seconds": 6,
        "expired_leases": 7,
    }
    old_statuses = {
        status: maintenance_notification_jobs.labels(status=status)._value.get()
        for status in statuses
    }
    metrics = (
        maintenance_notification_retried_jobs,
        maintenance_notification_oldest_pending_seconds,
        maintenance_notification_expired_leases,
        maintenance_notification_metrics_collection_success,
    )
    old_values = {metric: metric._value.get() for metric in metrics}

    try:
        publisher.publish_snapshot(snapshot)
        for status in statuses:
            assert (
                maintenance_notification_jobs.labels(status=status)._value.get()
                == snapshot[status]
            )
        assert maintenance_notification_retried_jobs._value.get() == 5
        assert maintenance_notification_oldest_pending_seconds._value.get() == 6
        assert maintenance_notification_expired_leases._value.get() == 7
        assert maintenance_notification_metrics_collection_success._value.get() == 1

        publisher.record_collection_failure()
        assert maintenance_notification_metrics_collection_success._value.get() == 0
    finally:
        for status, value in old_statuses.items():
            maintenance_notification_jobs.labels(status=status).set(value)
        for metric, value in old_values.items():
            metric.set(value)
