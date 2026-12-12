"""Ports for durable maintenance notification delivery and queue metrics."""

from datetime import datetime
from typing import Protocol

from ...domain.maintenance.notification_job import MaintenanceNotificationJob


class MaintenanceNotificationIdempotencyConflict(ValueError):
    """An idempotency key was reused for a different notification payload."""


class MaintenanceNotificationJobStore(Protocol):
    def enqueue(
        self,
        idempotency_key: str,
        payload: dict,
        issue_count: int,
        now: datetime,
        trace_context: dict[str, str] | None = None,
    ) -> MaintenanceNotificationJob:
        ...

    def get(self, job_id: str) -> MaintenanceNotificationJob | None:
        ...


class MaintenanceNotificationWorkerStore(Protocol):
    """Claim, complete, and retry jobs from a maintenance worker."""

    def claim_next(
        self, now: datetime, lease_seconds: int, max_attempts: int
    ) -> MaintenanceNotificationJob | None:
        ...

    def complete(
        self, job_id: str, attempt: int, now: datetime
    ) -> MaintenanceNotificationJob | None:
        ...

    def fail(
        self,
        job_id: str,
        attempt: int,
        error_code: str,
        now: datetime,
        max_attempts: int,
        retry_delay_seconds: int,
    ) -> MaintenanceNotificationJob | None:
        ...


class MaintenanceNotificationQueueMetricsUnavailable(RuntimeError):
    """Raised when durable notification queue metrics cannot be refreshed."""


class MaintenanceNotificationQueueMetricsReader(Protocol):
    def observability_snapshot(self) -> dict[str, int | float]:
        ...


class MaintenanceNotificationQueueMetricsPublisher(Protocol):
    def publish_snapshot(self, snapshot: dict[str, int | float]) -> None:
        ...

    def record_collection_failure(self) -> None:
        ...
