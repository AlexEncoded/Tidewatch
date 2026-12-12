import pytest

from app.application.maintenance.notification_queue_metrics import (
    refresh_maintenance_notification_queue_metrics,
)
from app.application.maintenance.notification_ports import (
    MaintenanceNotificationQueueMetricsUnavailable,
)


def test_notification_queue_metrics_refresh_publishes_snapshot():
    snapshot = {"pending": 2}
    events = []

    class Reader:
        def observability_snapshot(self):
            events.append("read")
            return snapshot

    class Publisher:
        def publish_snapshot(self, value):
            events.append(("publish", value))

        def record_collection_failure(self):
            raise AssertionError("successful collection must not record a failure")

    refresh_maintenance_notification_queue_metrics(Reader(), Publisher())
    assert events == ["read", ("publish", snapshot)]


def test_notification_queue_metrics_refresh_records_collection_failure():
    events = []

    class Reader:
        def observability_snapshot(self):
            raise MaintenanceNotificationQueueMetricsUnavailable

    class Publisher:
        def publish_snapshot(self, snapshot):
            raise AssertionError("unavailable snapshot must not be published")

        def record_collection_failure(self):
            events.append("failure")

    with pytest.raises(MaintenanceNotificationQueueMetricsUnavailable):
        refresh_maintenance_notification_queue_metrics(Reader(), Publisher())
    assert events == ["failure"]
