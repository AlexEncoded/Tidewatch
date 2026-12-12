from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.adapters.postgres.maintenance.maintenance_entities import (
    MaintenanceNotificationJobEntity,
)
from app.adapters.postgres.maintenance.maintenance_notification_job_repository import (
    MaintenanceNotificationJobRepository,
)
from app.adapters.postgres.shared.database import Base, TidewatchSession
from app.application.maintenance.notification_ports import (
    MaintenanceNotificationIdempotencyConflict,
    MaintenanceNotificationQueueMetricsUnavailable,
)


@pytest.fixture
def repository():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, class_=TidewatchSession)() as db:
        yield MaintenanceNotificationJobRepository(db)
    engine.dispose()


def test_enqueue_is_idempotent_and_rejects_key_reuse_with_different_payload(repository):
    now = datetime(2026, 10, 26, 10, tzinfo=timezone.utc)
    payload = {"source": "tidewatch", "issues": [{"issue_type": "stale_buoy"}]}
    first = repository.enqueue("request-1", payload, 1, now)
    repeated = repository.enqueue("request-1", payload, 1, now)

    assert repeated.job_id == first.job_id
    assert repeated.status == "pending"
    assert repeated.payload == payload
    with pytest.raises(MaintenanceNotificationIdempotencyConflict):
        repository.enqueue("request-1", {"source": "other", "issues": []}, 0, now)


def test_trace_context_is_persisted_separately_from_notification_payload(repository):
    now = datetime(2026, 10, 26, 10, tzinfo=timezone.utc)
    payload = {"source": "tidewatch", "issues": []}
    trace_context = {"traceparent": "00-" + "a" * 32 + "-" + "b" * 16 + "-01"}

    queued = repository.enqueue("request-trace", payload, 0, now, trace_context)
    loaded = repository.get(queued.job_id)

    assert loaded.payload == payload
    assert loaded.trace_context == trace_context


def test_claim_failure_retry_and_completion_are_persisted(repository):
    now = datetime.now(timezone.utc)
    queued = repository.enqueue("request-2", {"issues": []}, 0, now)
    claimed = repository.claim_next(now, lease_seconds=30, max_attempts=3)

    retry = repository.fail(
        claimed.job_id,
        claimed.attempts,
        "delivery_failed",
        now,
        max_attempts=3,
        retry_delay_seconds=5,
    )
    assert retry.status == "pending"
    assert retry.last_error == "delivery_failed"
    assert retry.available_at.replace(tzinfo=timezone.utc) == now + timedelta(seconds=5)
    assert repository.claim_next(now + timedelta(seconds=4), 30, 3) is None

    second_attempt = repository.claim_next(now + timedelta(seconds=5), 30, 3)
    sent = repository.complete(
        second_attempt.job_id,
        second_attempt.attempts,
        now + timedelta(seconds=6),
    )
    assert sent.status == "sent"
    assert sent.completed_at.replace(tzinfo=timezone.utc) == now + timedelta(seconds=6)
    assert repository.get(queued.job_id).status == "sent"


def test_expired_notification_lease_can_be_reclaimed(repository):
    now = datetime.now(timezone.utc)
    queued = repository.enqueue("request-3", {"issues": []}, 0, now)
    first = repository.claim_next(now, lease_seconds=5, max_attempts=3)

    reclaimed = repository.claim_next(now + timedelta(seconds=5), 5, 3)

    assert reclaimed.job_id == queued.job_id == first.job_id
    assert reclaimed.attempts == 2
    assert reclaimed.status == "processing"


def test_observability_snapshot_reports_queue_depth_retries_and_expired_leases(
    repository,
):
    now = datetime(2026, 10, 26, 10, tzinfo=timezone.utc)
    pending = repository.enqueue(
        "metrics-pending", {"issues": []}, 0, now - timedelta(minutes=5)
    )
    processing = repository.enqueue(
        "metrics-processing", {"issues": []}, 0, now - timedelta(seconds=20)
    )
    sent = repository.enqueue("metrics-sent", {"issues": []}, 0, now)
    failed = repository.enqueue("metrics-failed", {"issues": []}, 0, now)
    processing_entity = repository.db.get(
        MaintenanceNotificationJobEntity, processing.job_id
    )
    processing_entity.status = "processing"
    processing_entity.attempts = 2
    processing_entity.lease_expires_at = now - timedelta(seconds=10)
    repository.db.get(MaintenanceNotificationJobEntity, sent.job_id).status = "sent"
    repository.db.get(MaintenanceNotificationJobEntity, failed.job_id).status = "failed"
    repository.db.commit()

    snapshot = repository.observability_snapshot(now)

    assert snapshot == {
        "pending": 1,
        "processing": 1,
        "sent": 1,
        "failed": 1,
        "retried_jobs": 1,
        "oldest_pending_seconds": 300,
        "expired_leases": 1,
    }
    assert repository.get(pending.job_id).status == "pending"


def test_observability_snapshot_translates_database_errors_and_rolls_back():
    class BrokenSession:
        rolled_back = False

        def execute(self, statement):
            raise SQLAlchemyError("database unavailable")

        def rollback(self):
            self.rolled_back = True

    db = BrokenSession()
    repository = MaintenanceNotificationJobRepository(db)

    with pytest.raises(MaintenanceNotificationQueueMetricsUnavailable) as raised:
        repository.observability_snapshot()

    assert isinstance(raised.value.__cause__, SQLAlchemyError)
    assert db.rolled_back
