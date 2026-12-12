from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.adapters.postgres.shared.database import Base, TidewatchSession, engine
from app.adapters.postgres.fleet.entities import BuoyEntity, DeviceEntity
from app.adapters.postgres.sensors.entities import TemperatureReadingEntity
from app.adapters.postgres.telemetry.telemetry_unit_of_work import SQLAlchemyTelemetryBatchUnitOfWork
from app.adapters.postgres.telemetry.telemetry_jobs import TelemetryIngestionJobRepository
from app.adapters.postgres.telemetry.telemetry_ingestion import TelemetryIngestionRepository
from app.adapters.postgres.telemetry.telemetry_entities import TelemetryIngestionJobEntity
from app.adapters.prometheus.telemetry_metrics import PrometheusTelemetryMetrics
from app.application.telemetry.ports import TelemetryQueueMetricsUnavailable
from app.application.sensors.sensor_snapshot_factory import DomainSensorTelemetrySnapshotFactory
from app.domain.telemetry.job import TelemetryJobIdempotencyConflict
from app.workers.telemetry_job_worker import process_next_telemetry_job


class CapturingMetric:
    def __init__(self, metrics, name):
        self.metrics = metrics
        self.name = name

    def labels(self, **labels):
        self.metrics.labels[self.name] = labels
        return self

    def set(self, value):
        self.metrics.values[self.name] = value

    def inc(self):
        return None


class CapturingMetrics:
    def __init__(self):
        self.labels = {}
        self.values = {}

    def metric(self, name):
        return CapturingMetric(self, name)


def process_next_job(job_repository, metrics=None):
    db = job_repository.db
    return process_next_telemetry_job(
        job_repository,
        gateway=TelemetryIngestionRepository(db),
        unit_of_work=SQLAlchemyTelemetryBatchUnitOfWork(db),
        metrics=metrics or PrometheusTelemetryMetrics(),
        snapshot_factory=DomainSensorTelemetrySnapshotFactory(),
        lease_seconds=30,
        max_attempts=5,
    )


@pytest.fixture
def job_repository():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, class_=TidewatchSession)() as db:
        db.add(
            BuoyEntity(
                id="TW-JOB",
                name="Queue test buoy",
                status="active",
                created_at=datetime(2026, 10, 1, tzinfo=timezone.utc),
            )
        )
        db.commit()
        yield TelemetryIngestionJobRepository(db)
    engine.dispose()


def test_enqueue_creates_pending_job_with_payload(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    payload = {"temperatures": [{"temperature_celsius": 19.5}]}

    job = job_repository.enqueue("TW-JOB", payload, now)

    assert len(job.job_id) == 32
    assert job.buoy_id == "TW-JOB"
    assert job.payload == payload
    assert job.status == "pending"
    assert job.attempts == 0
    assert job_repository.get(job.job_id) == job


def test_telemetry_job_persists_trace_context_separately_from_payload(job_repository) -> None:
    trace_context = {
        "traceparent": "00-11111111111111111111111111111111-2222222222222222-01",
        "tracestate": "vendor=value",
    }
    job = job_repository.enqueue(
        "TW-JOB",
        {"temperatures": [{"temperature_celsius": 19.5}]},
        trace_context=trace_context,
    )

    assert job.trace_context == trace_context
    assert "traceparent" not in job.payload
    assert job_repository.get(job.job_id).trace_context == trace_context


def test_enqueue_returns_existing_job_for_repeated_idempotency_key(job_repository) -> None:
    first_result = job_repository.enqueue_with_result(
        "TW-JOB", {"temperatures": [{"temperature_celsius": 19.5}]},
        idempotency_key="simulator-cycle-1",
    )
    repeated_result = job_repository.enqueue_with_result(
        "TW-JOB", {"temperatures": [{"temperature_celsius": 20.5}]},
        idempotency_key="simulator-cycle-1",
    )
    first = first_result.job
    repeated = repeated_result.job

    assert first_result.created is True
    assert repeated_result.created is False
    assert repeated.job_id == first.job_id
    assert repeated.payload == first.payload
    assert repeated.idempotency_key == "simulator-cycle-1"


def test_idempotency_key_rejects_a_different_request_fingerprint(job_repository) -> None:
    job_repository.enqueue(
        "TW-JOB",
        {"temperatures": [{"temperature_celsius": 19.5}]},
        idempotency_key="cycle-with-fingerprint",
        idempotency_fingerprint="a" * 64,
    )

    with pytest.raises(TelemetryJobIdempotencyConflict):
        job_repository.enqueue(
            "TW-JOB",
            {"temperatures": [{"temperature_celsius": 20.5}]},
            idempotency_key="cycle-with-fingerprint",
            idempotency_fingerprint="b" * 64,
        )


def test_same_request_fingerprint_returns_the_existing_job(job_repository) -> None:
    original = job_repository.enqueue(
        "TW-JOB", {"temperatures": []}, idempotency_key="same-request",
        idempotency_fingerprint="c" * 64,
    )

    repeated = job_repository.enqueue(
        "TW-JOB", {"temperatures": []}, idempotency_key="same-request",
        idempotency_fingerprint="c" * 64,
    )

    assert repeated.job_id == original.job_id


def test_idempotency_key_is_scoped_to_its_buoy(job_repository) -> None:
    job_repository.db.add(
        BuoyEntity(
            id="TW-JOB-2",
            name="Second queue test buoy",
            status="active",
            created_at=datetime(2026, 10, 1, tzinfo=timezone.utc),
        )
    )
    job_repository.db.commit()

    first = job_repository.enqueue(
        "TW-JOB", {"temperatures": []}, idempotency_key="cycle-1"
    )
    second = job_repository.enqueue(
        "TW-JOB-2", {"temperatures": []}, idempotency_key="cycle-1"
    )

    assert first.job_id != second.job_id
    assert first.buoy_id == "TW-JOB"
    assert second.buoy_id == "TW-JOB-2"


def test_observability_snapshot_reports_queue_depth_and_expired_leases(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    job_repository.enqueue("TW-JOB", {}, now)
    job_repository.claim_next(now, lease_seconds=10)

    snapshot = job_repository.observability_snapshot(now + timedelta(seconds=70))

    assert snapshot["pending"] == 0
    assert snapshot["processing"] == 1
    assert snapshot["oldest_pending_seconds"] == 0
    assert snapshot["expired_leases"] == 1


def test_observability_snapshot_translates_database_errors_and_rolls_back() -> None:
    class BrokenSession:
        rolled_back = False

        def execute(self, statement):
            raise SQLAlchemyError("database unavailable")

        def rollback(self) -> None:
            self.rolled_back = True

    db = BrokenSession()
    repository = TelemetryIngestionJobRepository(db)

    with pytest.raises(TelemetryQueueMetricsUnavailable) as raised:
        repository.observability_snapshot()

    assert isinstance(raised.value.__cause__, SQLAlchemyError)
    assert db.rolled_back


def test_observability_snapshot_preserves_application_error_when_rollback_fails() -> None:
    class BrokenSession:
        def execute(self, statement):
            raise SQLAlchemyError("query failed")

        def rollback(self) -> None:
            raise SQLAlchemyError("connection is unavailable")

    repository = TelemetryIngestionJobRepository(BrokenSession())

    with pytest.raises(TelemetryQueueMetricsUnavailable) as raised:
        repository.observability_snapshot()

    assert str(raised.value.__cause__) == "query failed"


def test_telemetry_batch_unit_of_work_rolls_back_repository_commits_on_failure(job_repository) -> None:
    db = job_repository.db
    unit_of_work = SQLAlchemyTelemetryBatchUnitOfWork(db)

    def persist_then_fail() -> None:
        db.add(
            BuoyEntity(
                id="TW-ROLLBACK",
                name="Must not persist",
                status="active",
                created_at=datetime(2026, 10, 1, tzinfo=timezone.utc),
            )
        )
        db.commit()
        raise RuntimeError("simulated batch failure")

    assert isinstance(db, TidewatchSession)
    with pytest.raises(RuntimeError, match="simulated batch failure"):
        unit_of_work.run_atomically(persist_then_fail)

    assert db.get(BuoyEntity, "TW-ROLLBACK") is None


def test_worker_processes_job_and_commits_readings_with_completion(job_repository) -> None:
    job = job_repository.enqueue(
        "TW-JOB", {"temperatures": [{"temperature_celsius": 19.5}]}
    )

    assert process_next_job(job_repository) is True

    completed = job_repository.get(job.job_id)
    assert completed is not None
    assert completed.status == "completed"
    assert job_repository.db.query(TemperatureReadingEntity).count() == 1


def test_worker_publishes_runtime_metrics_and_uses_enqueue_time_for_clock_offset(
    job_repository, monkeypatch
) -> None:
    metrics = CapturingMetrics()
    job_repository.db.add(
        DeviceEntity(
            device_id="runtime-unit-a",
            buoy_id="TW-JOB",
            sensor_channel="A",
            status="active",
            registered_at=datetime(2026, 10, 1, tzinfo=timezone.utc),
        )
    )
    job_repository.db.commit()
    received_at = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    job = job_repository.enqueue(
        "TW-JOB",
        {
            "device_id": "runtime-unit-a",
            "temperatures": [
                {
                    "temperature_celsius": 19.5,
                    "sensor_channel": "A",
                    "measured_at": (received_at + timedelta(seconds=7)).isoformat(),
                }
            ],
            "device_runtime": {
                "cpu_usage_percent": 73.5,
                "memory_usage_percent": 81.25,
                    "measured_at": (received_at + timedelta(seconds=7)).isoformat(),
            },
            "device_communications": {
                    "measured_at": (received_at + timedelta(seconds=7)).isoformat(),
                "packet_loss_percent": 7.5,
                "round_trip_latency_ms": 2450,
                "signal_strength_dbm": -83.5,
                "signal_to_noise_ratio_db": 12.25,
            },
        },
        now=received_at,
    )
    assert job.created_at.replace(tzinfo=timezone.utc) == received_at
    assert job.payload["temperatures"][0]["measured_at"].startswith(
        "2026-10-15T10:00:07"
    )

    assert process_next_job(job_repository, metrics) is True

    completed = job_repository.get(job.job_id)
    assert completed is not None and completed.status == "completed"
    device = job_repository.db.get(DeviceEntity, "runtime-unit-a")
    assert device is not None
    assert device.last_seen_at.replace(tzinfo=timezone.utc) == received_at
    assert {
        name: metrics.values[name]
        for name in (
            "device_cpu_usage_percent",
            "device_memory_usage_percent",
            "device_packet_loss_percent",
            "device_round_trip_latency_ms",
            "device_signal_strength_dbm",
            "device_signal_to_noise_ratio_db",
        )
    } == {
        "device_cpu_usage_percent": 73.5,
        "device_memory_usage_percent": 81.25,
        "device_packet_loss_percent": 7.5,
        "device_round_trip_latency_ms": 2450,
        "device_signal_strength_dbm": -83.5,
        "device_signal_to_noise_ratio_db": 12.25,
    }
    assert metrics.values["device_clock_offset_seconds"] == 7
    assert metrics.values["device_last_seen_timestamp_seconds"] == received_at.timestamp()
    assert metrics.values["buoy_last_seen_timestamp_seconds"] == received_at.timestamp()
    assert all(
        metrics.labels[name] == {
            "buoy_id": "TW-JOB",
            "device_id": "runtime-unit-a",
            "sensor_channel": "A",
        }
        for name in metrics.values
        if name.startswith("device_")
        and name not in {"device_last_seen_timestamp_seconds"}
    )


def test_worker_retries_invalid_batch_without_persisting_readings(job_repository) -> None:
    job = job_repository.enqueue(
        "TW-JOB", {"temperatures": [{"temperature_celsius": 999}]}
    )

    assert process_next_job(job_repository) is True

    failed_attempt = job_repository.get(job.job_id)
    assert failed_attempt is not None
    assert failed_attempt.status == "pending"
    assert failed_attempt.attempts == 1
    assert "Sea temperature must be between -5 and 45" in failed_attempt.last_error
    assert job_repository.db.query(TemperatureReadingEntity).count() == 0


def test_claim_sets_processing_lease_and_prevents_early_reclaim(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    enqueued = job_repository.enqueue("TW-JOB", {}, now)

    claimed = job_repository.claim_next(now, lease_seconds=30)

    assert claimed is not None
    assert claimed.job_id == enqueued.job_id
    assert claimed.status == "processing"
    assert claimed.attempts == 1
    assert claimed.lease_expires_at.replace(tzinfo=timezone.utc) == now + timedelta(seconds=30)
    assert job_repository.claim_next(now + timedelta(seconds=29), 30) is None


def test_expired_lease_can_be_reclaimed(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    job_repository.enqueue("TW-JOB", {}, now)
    first_claim = job_repository.claim_next(now, lease_seconds=10)

    reclaimed = job_repository.claim_next(now + timedelta(seconds=10), lease_seconds=10)

    assert reclaimed is not None
    assert reclaimed.job_id == first_claim.job_id
    assert reclaimed.attempts == 2
    assert reclaimed.status == "processing"


def test_worker_can_renew_only_its_active_lease(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    enqueued = job_repository.enqueue("TW-JOB", {}, now)
    claimed = job_repository.claim_next(now, lease_seconds=10)

    renewed = job_repository.renew_lease(
        enqueued.job_id, claimed.attempts, now + timedelta(seconds=5), 20
    )
    stale_renewal = job_repository.renew_lease(
        enqueued.job_id, claimed.attempts - 1, now + timedelta(seconds=5), 20
    )

    assert renewed.lease_expires_at.replace(tzinfo=timezone.utc) == now + timedelta(seconds=25)
    assert stale_renewal is None


def test_failure_schedules_retry_then_marks_exhausted_job_failed(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    enqueued = job_repository.enqueue("TW-JOB", {}, now)
    first_attempt = job_repository.claim_next(now, lease_seconds=10)

    retry = job_repository.fail(
        first_attempt.job_id,
        first_attempt.attempts,
        "temporary",
        now,
        max_attempts=2,
        retry_delay_seconds=5,
    )

    assert retry.status == "pending"
    assert retry.available_at.replace(tzinfo=timezone.utc) == now + timedelta(seconds=5)
    assert job_repository.claim_next(now + timedelta(seconds=4), 10) is None
    second_attempt = job_repository.claim_next(now + timedelta(seconds=5), 10)
    failed = job_repository.fail(
        second_attempt.job_id,
        second_attempt.attempts,
        "permanent",
        now + timedelta(seconds=5),
        max_attempts=2,
        retry_delay_seconds=5,
    )

    assert failed.status == "failed"
    assert failed.last_error == "permanent"
    assert job_repository.claim_next(now + timedelta(days=1), 10) is None
    assert job_repository.get(enqueued.job_id).status == "failed"


def test_completion_only_applies_to_a_processing_job(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    enqueued = job_repository.enqueue("TW-JOB", {}, now)

    assert job_repository.complete(enqueued.job_id, 0, now) is None
    claimed = job_repository.claim_next(now, lease_seconds=10)
    completed = job_repository.complete(enqueued.job_id, claimed.attempts, now)

    assert completed.status == "completed"
    assert completed.completed_at.replace(tzinfo=timezone.utc) == now
    assert completed.lease_expires_at is None


def test_invalid_lease_and_retry_policy_are_rejected(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)

    with pytest.raises(ValueError, match="lease"):
        job_repository.claim_next(now, lease_seconds=0)

    job = job_repository.enqueue("TW-JOB", {}, now)
    claimed = job_repository.claim_next(now, lease_seconds=10)
    with pytest.raises(ValueError, match="Retry attempts"):
        job_repository.fail(
            claimed.job_id,
            claimed.attempts,
            "temporary",
            now,
            max_attempts=0,
            retry_delay_seconds=0,
        )

    assert job_repository.get(job.job_id).status == "processing"


def test_expired_job_is_terminal_after_maximum_claims(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    enqueued = job_repository.enqueue("TW-JOB", {}, now)
    job_repository.claim_next(now, lease_seconds=1, max_attempts=2)
    job_repository.claim_next(
        now + timedelta(seconds=1), lease_seconds=1, max_attempts=2
    )

    assert (
        job_repository.claim_next(
            now + timedelta(seconds=2), lease_seconds=1, max_attempts=2
        )
        is None
    )
    terminal = job_repository.get(enqueued.job_id)
    assert terminal.status == "failed"
    assert terminal.last_error == "Worker lease expired after maximum attempts"


def test_stale_worker_attempt_cannot_finish_a_reclaimed_job(job_repository) -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
    enqueued = job_repository.enqueue("TW-JOB", {}, now)
    first_attempt = job_repository.claim_next(now, lease_seconds=1)
    second_attempt = job_repository.claim_next(now + timedelta(seconds=1), lease_seconds=10)

    assert job_repository.complete(
        enqueued.job_id, first_attempt.attempts, now + timedelta(seconds=2)
    ) is None
    assert job_repository.fail(
        enqueued.job_id,
        first_attempt.attempts,
        "stale failure",
        now + timedelta(seconds=2),
        max_attempts=5,
        retry_delay_seconds=1,
    ) is None
    assert job_repository.get(enqueued.job_id).status == "processing"
    assert second_attempt.attempts == 2


@pytest.mark.skipif(
    engine.dialect.name != "postgresql",
    reason="Concurrent row claiming requires PostgreSQL row locks",
)
def test_concurrent_workers_claim_distinct_telemetry_jobs() -> None:
    session_factory = sessionmaker(
        bind=engine, class_=TidewatchSession, expire_on_commit=False
    )
    buoy_id = uuid4().hex
    now = datetime(2000, 1, 1, tzinfo=timezone.utc)
    barrier = Barrier(3)

    try:
        with session_factory() as db:
            db.add(
                BuoyEntity(
                    id=buoy_id,
                    name="Concurrent queue test buoy",
                    status="active",
                    created_at=now,
                )
            )
            db.commit()
            repository = TelemetryIngestionJobRepository(db)
            enqueued = [
                repository.enqueue(buoy_id, {"sample": index}, now)
                for index in range(2)
            ]

        def claim_one_job() -> str | None:
            barrier.wait(timeout=10)
            with session_factory() as db:
                claimed = TelemetryIngestionJobRepository(db).claim_next(
                    now, lease_seconds=60
                )
                return claimed.job_id if claimed is not None else None

        with ThreadPoolExecutor(max_workers=2) as workers:
            claims = [workers.submit(claim_one_job) for _ in range(2)]
            barrier.wait(timeout=10)
            claimed_ids = [claim.result(timeout=15) for claim in claims]

        assert set(claimed_ids) == {job.job_id for job in enqueued}
        with session_factory() as db:
            persisted = [
                db.get(TelemetryIngestionJobEntity, job.job_id)
                for job in enqueued
            ]
            assert all(
                job.status == "processing" and job.attempts == 1
                for job in persisted
            )
    finally:
        with session_factory() as db:
            db.execute(
                delete(TelemetryIngestionJobEntity).where(
                    TelemetryIngestionJobEntity.buoy_id == buoy_id
                )
            )
            db.execute(delete(BuoyEntity).where(BuoyEntity.id == buoy_id))
            db.commit()
